"""Tools 8 and 9: save_search and check_new_jobs - the watchlist (see app/watchlist.py)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app import watchlist
from app.tools import tool
from app.tools.search_jobs import _short


class SaveSearchArgs(BaseModel):
    keywords: str = Field(default="", description="1-3 short words from the job title, e.g. 'barista'. May be empty.")
    job_type: Literal["student", "part-time", "internship", "full-time"] | None = Field(
        default=None, description="Kind of work: student job, part-time, internship or full-time.")
    region: Literal["flanders", "wallonia", "brussels"] | None = Field(default=None, description="Belgian region.")
    city: str | None = Field(default=None, description="City or municipality, e.g. 'Antwerp'.")
    language: Literal["nl", "fr", "de", "en"] | None = Field(
        default=None, description="Language of the ad. Leave EMPTY unless the user explicitly asks for one.")
    name: str | None = Field(default=None, max_length=80, description="Optional short name for the search.")


class CheckNewJobsArgs(BaseModel):
    search_id: int | None = Field(default=None, ge=1,
                                  description="The id of one saved search. Leave EMPTY to check all saved searches.")


def _slim(job) -> dict:
    return {"id": job.id, "title": job.title, "company": job.company, "city": job.city, "region": job.region,
            "job_type": job.job_type, "language": job.language, "posted_at": job.posted_at, "url": job.url,
            "summary": _short(job.description)}


@tool(
    "save_search",
    """Save the current search so the user can later ask for NEW vacancies only (a watchlist). Use it when the user
    says 'keep an eye on', 'watch', 'notify me about' or 'save this search'. The vacancies that exist now are not
    reported as new later.""",
    SaveSearchArgs,
)
def save_search(args: SaveSearchArgs) -> dict:
    params = args.model_dump(exclude={"name"})
    try:
        saved = watchlist.save_search(params, args.name)
    except watchlist.WatchlistError as e:
        raise ValueError(str(e)) from None
    return {"saved_search": {"id": saved["id"], "name": saved["name"], "params": saved["params"]},
            "already_saved": saved["already_saved"],
            "message": ("This search was already saved." if saved["already_saved"] else
                        f"Saved. {saved['baseline']} vacancies exist now. There are NO automatic alerts: the user must ask "
                        "'anything new?' (or press Check in the Jobs tab) to see only the newer ones.")}


@tool(
    "check_new_jobs",
    """Check the saved searches (the watchlist) for vacancies the user has NOT seen yet. Use it when the user asks
    'anything new?' or 'check my saved searches'. Returns only new vacancies, each reported once.""",
    CheckNewJobsArgs,
    timeout=120,
)
def check_new_jobs(args: CheckNewJobsArgs) -> dict:
    if args.search_id is None and not watchlist.list_searches():
        return {"count": 0, "jobs": [], "searches": [],
                "message": "There are no saved searches yet. Ask the user to save a search first."}
    try:
        results = watchlist.check_new(args.search_id)
    except watchlist.WatchlistError as e:
        raise ValueError(str(e)) from None
    jobs: dict[str, dict] = {}
    for r in results:
        for job in r["new_jobs"]:
            jobs.setdefault(job.id, _slim(job))
    return {
        "count": len(jobs), "data_source": "live", "jobs": list(jobs.values()),
        "searches": [{"id": r["id"], "name": r["name"], "new": len(r["new_jobs"]), "looked_at": r["checked"]}
                     for r in results],
        "note": "Only vacancies not reported before are listed. The list is the free Le Forem copy on this computer; "
                "it covers Wallonia and Brussels well and Flanders only partly.",
    }
