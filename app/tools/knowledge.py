"""Tool 7: search_knowledge - facts about student work in Belgium from our own knowledge files (RAG)."""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.rag.retriever import search
from app.tools import tool


class SearchKnowledgeArgs(BaseModel):
    query: str = Field(min_length=3, max_length=300,
                       description="The question in plain words, e.g. 'how many hours can a student work' or "
                                   "'tips for a job interview'. Any language.")
    limit: int = Field(default=3, ge=1, le=5, description="How many passages to return (default 3).")


@tool(
    "search_knowledge",
    """Look up facts and advice about student work in Belgium: student contracts and the hour limit, flexi-jobs,
    internships, working as a student from outside the EU, CV tips, motivation letters and job interviews.
    Use this for general questions that are NOT about one specific vacancy. Answer ONLY from the returned
    passages and name the source file.""",
    SearchKnowledgeArgs,
)
def search_knowledge(args: SearchKnowledgeArgs) -> dict:
    found = search(args.query, limit=args.limit)
    passages = found["passages"]
    if not passages:
        return {"passages": [], "message": "Nothing in the knowledge files answers this. Say that you do not know "
                                           "and point to an official source (the school's student service, "
                                           "student.be or the social security office)."}
    origins = list(dict.fromkeys(p["origin"] for p in passages if p["origin"]))
    return {
        "passages": [{k: p[k] for k in ("source", "section", "text", "score")} for p in passages],
        "attribution": "Source files: " + ", ".join(dict.fromkeys(p["source"] for p in passages))
                       + (". " + " ".join(origins) if origins else ""),
        "note": "Rules change often: tell the student to confirm important numbers with an official source.",
    }
