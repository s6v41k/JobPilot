"""Session notes: the "rolling summary" of the conversation (assignment extra e: memory).

The agent keeps the last few turns word for word (`Agent.max_turns`). Older turns are removed from the history
to keep the prompt short and fast. Without a summary the assistant would then forget WHICH vacancies it showed,
so "save the first one from the Brussels search" would no longer work.

Design decision: the summary is built by plain code from what the TOOLS returned, not by asking the model to
summarise. Reasons: (1) a model call on this CPU-only laptop costs 20-60 s, (2) a model can invent details in a
summary, a list of ids copied from tool results cannot, (3) it can be tested exactly.

What is remembered: the searches that were made, the vacancies that were shown (id, title, company, city) and
the vacancies that were saved to the tracker. The text is added to the system prompt as "Earlier in this
conversation".
"""
from __future__ import annotations

import json

MAX_SEARCHES = 6          # how many old searches are kept (newest last)
MAX_JOBS = 12             # how many old vacancies are kept (newest last)
MAX_SAVED = 8


def _describe_search(args: dict) -> str:
    """'barista, student, Brussels' from the arguments of a search_jobs call."""
    parts = [str(args.get(k)) for k in ("keywords", "job_type", "city", "region") if args.get(k)]
    return ", ".join(parts) or "latest vacancies"


def _line(job: dict) -> str:
    where = f", {job['city']}" if job.get("city") else ""
    company = f" - {job['company']}" if job.get("company") else ""
    return f"{job['id']}: {job.get('title') or 'untitled'}{company}{where}"


class SessionNotes:
    """Collects the facts of turns that were dropped from the history."""

    def __init__(self) -> None:
        self.searches: list[str] = []
        self.jobs: dict[str, dict] = {}            # id -> job (insertion order = age)
        self.saved: list[str] = []

    def clear(self) -> None:
        self.searches.clear()
        self.jobs.clear()
        self.saved.clear()

    def absorb(self, messages: list[dict]) -> None:
        """Take the facts out of messages that are about to be forgotten. Never raises."""
        for m in messages:
            try:
                if m.get("role") == "assistant":
                    for call in m.get("tool_calls") or []:
                        fn = call.get("function") or {}
                        args = fn.get("arguments") or {}
                        if fn.get("name") == "search_jobs":
                            self._add_search(_describe_search(args))
                        elif fn.get("name") == "save_application" and args.get("job_id"):
                            self._add_saved(str(args["job_id"]))
                elif m.get("role") == "tool" and m.get("tool_name") == "search_jobs":
                    jobs = json.loads(m["content"])["data"]["jobs"]
                    for job in jobs:
                        if job.get("id"):
                            self.jobs.pop(job["id"], None)      # re-insert: a vacancy shown again is "newer"
                            self.jobs[job["id"]] = job
            except Exception:                                   # a strange message must never break a chat
                continue
        while len(self.jobs) > MAX_JOBS:
            self.jobs.pop(next(iter(self.jobs)))

    def _add_search(self, text: str) -> None:
        self.searches.append(text)
        del self.searches[:-MAX_SEARCHES]

    def _add_saved(self, job_id: str) -> None:
        if job_id not in self.saved:
            self.saved.append(job_id)
        del self.saved[:-MAX_SAVED]

    def is_empty(self) -> bool:
        return not (self.searches or self.jobs or self.saved)

    def text(self) -> str:
        """The block that is added to the system prompt ('' when there is nothing to remember)."""
        if self.is_empty():
            return ""
        lines = ["Earlier in this conversation (older messages were shortened; these ids are real, use them with the tools):"]
        if self.searches:
            lines.append("- Searches made: " + "; ".join(self.searches))
        if self.jobs:
            lines.append("- Vacancies shown:")
            lines += [f"  * {_line(job)}" for job in self.jobs.values()]
        if self.saved:
            lines.append("- Saved to the tracker: " + ", ".join(self.saved))
        return "\n".join(lines)
