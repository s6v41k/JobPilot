"""Tests for the session notes (rolling summary) and the knowledge search (RAG). No model is needed:
the embedding model is replaced by a tiny fake. The knowledge texts used by the RAG tests are written here
(test data); the real files in knowledge/ are only checked for their format."""
import json

import numpy as np
import pytest

from app.agent.memory import MAX_JOBS, SessionNotes
from app.agent.prompts import build_system_prompt
from app.llm import LLMError
from app.rag import ingest, retriever
from app.rag.ingest import Chunk, chunks_of_file, load_chunks
from app.tools import call_tool
from tests.test_agent import FakeClient, agent, calls, says, kinds  # noqa: F401  (the autouse fixture is imported too)
from tests.test_agent import quiet  # noqa: F401


# ------------------------------------------------------------------ session notes
def search_turn(jobs, **args):
    """The messages a search_jobs call leaves in the history (test data)."""
    slim = {"ok": True, "data": {"count": len(jobs), "jobs": jobs}}
    return [{"role": "user", "content": "find jobs"},
            {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "search_jobs", "arguments": args}}]},
            {"role": "tool", "tool_name": "search_jobs", "content": json.dumps(slim)},
            {"role": "assistant", "content": "Here they are."}]


def test_notes_remember_searches_and_vacancies_of_forgotten_turns():
    notes = SessionNotes()
    notes.absorb(search_turn([{"id": "t:1", "title": "Test barista", "company": "TestCo", "city": "Gent"}],
                             keywords="barista", city="Gent"))
    text = notes.text()
    assert "Earlier in this conversation" in text
    assert "barista, Gent" in text and "t:1: Test barista - TestCo, Gent" in text


def test_notes_remember_what_was_saved_and_start_empty():
    notes = SessionNotes()
    assert notes.text() == "" and notes.is_empty()
    notes.absorb([{"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "save_application", "arguments": {"job_id": "t:1"}}}]}])
    assert "Saved to the tracker: t:1" in notes.text()
    notes.clear()
    assert notes.text() == ""


def test_notes_keep_only_the_newest_vacancies_and_survive_strange_messages():
    notes = SessionNotes()
    jobs = [{"id": f"t:{i}", "title": f"Test job {i}", "company": "TestCo", "city": "Gent"} for i in range(MAX_JOBS + 5)]
    notes.absorb(search_turn(jobs))
    notes.absorb([{"role": "tool", "tool_name": "search_jobs", "content": "not json"}, {"role": "weird"}, {}])
    assert len(notes.jobs) == MAX_JOBS
    assert "t:0:" not in notes.text() and f"t:{MAX_JOBS + 4}:" in notes.text()


def test_system_prompt_contains_the_notes_only_when_there_are_some():
    assert "Earlier in this conversation" not in build_system_prompt()
    assert "Earlier in this conversation" in build_system_prompt(notes="Earlier in this conversation: x")


def test_agent_keeps_the_facts_of_turns_it_forgets():
    """With max_turns=1 the first search leaves the history, but its vacancy id stays known to the model."""
    a, client = agent(calls("search_jobs", {"keywords": "barista", "city": "Gent"}), says("Found one: t:1."),
                      says("Ok."), says("Sure."), max_turns=1)
    a.chat("Find a barista job in Gent")
    assert a.notes.is_empty()                                  # one turn: nothing forgotten yet
    a.chat("thanks")                                           # the first turn now leaves the history
    assert "t:1: Test barista" in a.notes.text()
    a.chat("and one more question")                            # the NEXT prompt carries the notes
    system = client.requests[-1]["messages"][0]["content"]
    assert "t:1: Test barista - TestCo, Gent" in system        # the model still sees it
    a.reset()
    assert a.notes.is_empty() and not a.history


# --------------------------------------------------------------------------- RAG
SAMPLE = """# Sample file

Source: test data (https://example.org/test).
Checked: 2026-01-01.

## First section

Dogs bark loudly at night.

## Second section

Cats sleep most of the day.

Cats also like boxes.
"""


def test_chunks_follow_the_sections_and_carry_their_origin(tmp_path):
    path = tmp_path / "sample.md"
    path.write_text(SAMPLE, encoding="utf-8")
    chunks = chunks_of_file(path)
    assert [c.section for c in chunks] == ["First section", "Second section"]
    assert chunks[0].title == "Sample file" and chunks[0].source == "sample.md"
    assert "https://example.org/test" in chunks[0].origin and "Checked: 2026-01-01" in chunks[0].origin
    assert "Cats also like boxes." in chunks[1].text


def test_long_sections_are_cut_at_paragraph_borders(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "MAX_CHUNK_WORDS", 5)
    path = tmp_path / "long.md"
    path.write_text("# Long\n\n## Part\n\none two three\n\nfour five six\n\nseven eight nine\n", encoding="utf-8")
    assert len(chunks_of_file(path)) == 3


def test_a_missing_or_empty_folder_gives_no_chunks(tmp_path):
    assert load_chunks(tmp_path) == [] and load_chunks(tmp_path / "nope") == []


def test_real_knowledge_files_have_source_date_and_sections():
    files = sorted(ingest.KNOWLEDGE_DIR.glob("*.md"))
    assert len(files) >= 5
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert "Source:" in text and "Checked:" in text, path.name
        assert all(c.text.strip() and c.origin for c in chunks_of_file(path)), path.name


def fake_embed(monkeypatch, vectors):
    """Make every text a vector: the word 'dog' / 'cat' decides the direction."""
    def embed_cached(texts):
        out = []
        for t in texts:
            low = t.lower()
            out.append(np.array([float("dog" in low), float("cat" in low), 0.05], dtype=np.float32))
        return out
    monkeypatch.setattr("app.matching.embed_cached", embed_cached)


def sample_chunks():
    return [Chunk("sample.md", "Sample file", "Dogs", "Dogs bark loudly at night.", "Source: test."),
            Chunk("sample.md", "Sample file", "Cats", "Cats sleep most of the day.", "Source: test.")]


def test_search_returns_the_closest_passage_first(monkeypatch):
    fake_embed(monkeypatch, None)
    found = retriever.search("do cats like boxes?", limit=2, chunks=sample_chunks())
    assert found["method"] == "vectors"
    assert found["passages"][0]["section"] == "Cats"


def test_search_says_nothing_when_no_passage_is_about_the_question(monkeypatch):
    fake_embed(monkeypatch, None)
    assert retriever.search("capital of France", chunks=sample_chunks())["passages"] == []


def test_search_falls_back_to_words_when_the_embedding_model_is_missing(monkeypatch):
    def broken(texts):
        raise LLMError("no embedding model")
    monkeypatch.setattr("app.matching.embed_cached", broken)
    found = retriever.search("when do cats sleep", chunks=sample_chunks())
    assert found["method"] == "words" and found["passages"][0]["section"] == "Cats"
    assert retriever.search("xyz qqq", chunks=sample_chunks())["passages"] == []


def test_search_knowledge_tool_returns_passages_with_sources(monkeypatch):
    fake_embed(monkeypatch, None)
    monkeypatch.setattr("app.rag.retriever.load_chunks", sample_chunks)
    result = call_tool("search_knowledge", {"query": "do dogs bark?"})
    assert result["ok"]
    data = result["data"]
    assert data["passages"][0]["source"] == "sample.md" and "Source files: sample.md" in data["sources"]


def test_search_knowledge_tool_handles_no_match_and_bad_arguments(monkeypatch):
    fake_embed(monkeypatch, None)
    monkeypatch.setattr("app.rag.retriever.load_chunks", sample_chunks)
    nothing = call_tool("search_knowledge", {"query": "capital of France"})
    assert nothing["ok"] and nothing["data"]["passages"] == [] and "do not know" in nothing["data"]["message"]
    assert not call_tool("search_knowledge", {"query": "x"})["ok"]            # too short
    assert not call_tool("search_knowledge", {})["ok"]


def test_the_prompt_teaches_the_knowledge_tool_only_when_it_is_allowed():
    assert "search_knowledge" in build_system_prompt()
    assert "call search_knowledge" not in build_system_prompt(tools=["search_jobs"])


# ------------------------------------------------- the tool-first guard for knowledge questions
@pytest.mark.parametrize("text,expected", [
    ("How many hours per year can a student work?", True),
    ("Hoeveel uren mag ik als student werken?", True),
    ("Puis-je faire un flexi-job en tant qu'etudiant ?", True),
    ("Do I need a signed agreement for an internship?", True),
    ("Tips for a job interview as a student?", True),
    ("Can a non-EU student work 20 hours a week?", True),
    ("Wie viele Stunden darf ein Student arbeiten?", True),
    ("Wie läuft ein Vorstellungsgespräch ab?", True),
    ("Find student jobs in Brussels", False),
    ("What is the capital of France?", False),
    ("Thanks, that is all", False),
])
def test_looks_like_knowledge_request(text, expected):
    from app.agent.language import looks_like_knowledge_request
    assert looks_like_knowledge_request(text) is expected


def test_a_knowledge_question_answered_without_a_tool_is_retracted_once(monkeypatch):
    monkeypatch.setattr("app.tools.knowledge.search", lambda q, limit=3: {"method": "vectors", "passages": [
        {"source": "test_file.md", "section": "Hours", "text": "A student may work 650 hours.", "origin": "Source: test.", "score": 0.8}]})
    a, client = agent(says("Let me check that for you."), calls("search_knowledge", {"query": "student hours"}),
                      says("650 hours (test_file.md)."))
    events = list(a.run("How many hours per year can a student work?"))
    assert "retract" in kinds(events) and "tool_call" in kinds(events)
    nudge = client.requests[1]["messages"][-1]["content"]
    assert "search_knowledge" in nudge and "STOP" in nudge
    assert events[-1]["text"] == "650 hours (test_file.md)."


def test_the_guard_names_both_tools_when_the_question_could_be_either(monkeypatch):
    a, client = agent(says("Sure!"), says("Sorry."))
    list(a.run("Is there a flexi-job in Ghent?"))
    nudge = client.requests[1]["messages"][-1]["content"]
    assert "search_jobs" in nudge and "search_knowledge" in nudge


def test_if_the_model_still_answers_from_memory_the_app_looks_it_up_itself(monkeypatch):
    monkeypatch.setattr("app.tools.knowledge.search", lambda q, limit=3: {"method": "vectors", "passages": [
        {"source": "test_file.md", "section": "Hours", "text": "A student may work 650 hours.", "origin": "Source: test.", "score": 0.8}]})
    # the model ignores the tool twice; the third answer is written after the app's own lookup
    a, client = agent(says("About 20 hours."), says("Still 20 hours."), says("650 hours (test_file.md)."))
    events = list(a.run("How many hours per year can a student work?"))
    names = [e["name"] for e in events if e["type"] == "tool_call"]
    assert names == ["search_knowledge"]                                  # one lookup, made by the app
    assert kinds(events).count("retract") == 2
    assert events[-1]["text"] == "650 hours (test_file.md)."
    last_messages = client.requests[-1]["messages"]
    assert last_messages[-1]["role"] == "tool" and "650 hours" in last_messages[-1]["content"]


def test_forced_lookup_is_not_used_for_ordinary_vacancy_questions():
    a, _ = agent(says("Sure."), says("Still nothing."))
    events = list(a.run("Find student jobs in Brussels"))
    assert [e for e in events if e["type"] == "tool_call"] == []


def test_the_tool_gives_its_sources_as_links_like_the_vacancy_tools(monkeypatch):
    """The web page reads `attribution` as a LIST of {text, url}. A string there once made the whole chat show
    'Lost the connection' (found in the demo rehearsal), so the shape is tested."""
    monkeypatch.setattr("app.tools.knowledge.search", lambda q, limit=3: {"method": "vectors", "passages": [
        {"source": "a.md", "title": "File A", "section": "S", "text": "t", "score": 0.8,
         "origin": "Source: Example (https://example.org/a). Checked: 2026-01-01."},
        {"source": "a.md", "title": "File A", "section": "T", "text": "u", "score": 0.7,
         "origin": "Source: Example (https://example.org/a). Checked: 2026-01-01."},
        {"source": "b.md", "title": "File B", "section": "S", "text": "v", "score": 0.6, "origin": "Source: team notes."}]})
    data = call_tool("search_knowledge", {"query": "anything"})["data"]
    assert data["attribution"] == [{"text": "File A (a.md)", "url": "https://example.org/a"}]      # one per file, only with a URL
    assert "b.md" in data["sources"]
