"""Watchlist: saved searches that report only the vacancies you have not seen yet.

A saved search is the set of filters of a search (keywords, type, region, city ...). When it is saved, the vacancies
that exist right now are marked as "seen" - the watchlist reports what is NEW after that. Every check marks the
vacancies it reports as seen, so the same vacancy is never reported twice.

Checks never spend Adzuna calls (25 per month): they only use the free Le Forem copy on this computer.
Refresh that copy first (Profile tab or POST /api/refresh) to find vacancies published since yesterday.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app import db
from app.providers.aggregator import search_all
from app.providers.base import Job, JobQuery

FILTERS = ("keywords", "job_type", "region", "city", "language", "experience_level")
MAX_SEARCHES = 20          # a student does not need more; it also bounds the time of "check all"
CHECK_LIMIT = 50           # vacancies looked at per saved search (the maximum of a search)


class WatchlistError(Exception):
    """A problem the user can understand (unknown search, too many searches ...)."""


def _clean(params: dict[str, Any]) -> dict[str, Any]:
    """Keep only real filters with a value; this is what is stored and compared."""
    cleaned = {k: v for k, v in params.items() if k in FILTERS and v not in (None, "")}
    if isinstance(cleaned.get("keywords"), str):
        cleaned["keywords"] = " ".join(cleaned["keywords"].split())
    if not cleaned.get("keywords"):
        cleaned.pop("keywords", None)
    return cleaned


def default_name(params: dict[str, Any]) -> str:
    """'barista, student, Brussels' - used when the user gives no name."""
    parts = [str(params[k]) for k in ("keywords", "job_type", "city", "region") if params.get(k)]
    return ", ".join(parts) or "all vacancies"


def _run(params: dict[str, Any], search=None) -> list[Job]:
    query = JobQuery(**params, limit=CHECK_LIMIT)
    return (search or search_all)(query, allow_adzuna=False).jobs        # looked up now, so tests can replace it


def _row(row) -> dict:
    return {"id": row["id"], "name": row["name"], "params": json.loads(row["params"]),
            "created_at": row["created_at"], "last_checked_at": row["last_checked_at"]}


def list_searches(db_path=None) -> list[dict]:
    with db.connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM searches ORDER BY id").fetchall()
        out = []
        for row in rows:
            item = _row(row)
            item["seen"] = conn.execute("SELECT COUNT(*) FROM seen_jobs WHERE search_id = ?", (row["id"],)).fetchone()[0]
            out.append(item)
    return out


def save_search(params: dict[str, Any], name: str | None = None, db_path=None, search=None) -> dict:
    """Save a search. The same filters saved twice give the existing search back (`already_saved`)."""
    params = _clean(params)
    JobQuery(**params)                                         # validates the values (raises ValueError)
    with db.connect(db_path) as conn:
        for row in conn.execute("SELECT * FROM searches").fetchall():
            if json.loads(row["params"]) == params:
                return {**_row(row), "already_saved": True, "baseline": 0}
        if conn.execute("SELECT COUNT(*) FROM searches").fetchone()[0] >= MAX_SEARCHES:
            raise WatchlistError(f"You already have {MAX_SEARCHES} saved searches. Delete one first.")
    jobs = _run(params, search)                                # the vacancies that exist now are not "new"
    with db.connect(db_path) as conn:
        cur = conn.execute("INSERT INTO searches (name, params, created_at, last_checked_at) VALUES (?, ?, ?, ?)",
                           ((name or default_name(params))[:80], json.dumps(params, sort_keys=True),
                            datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            datetime.now(timezone.utc).isoformat(timespec="seconds")))
        search_id = cur.lastrowid
        conn.executemany("INSERT OR IGNORE INTO seen_jobs (search_id, job_id) VALUES (?, ?)",
                         [(search_id, j.id) for j in jobs])
        row = conn.execute("SELECT * FROM searches WHERE id = ?", (search_id,)).fetchone()
    return {**_row(row), "already_saved": False, "baseline": len(jobs)}


def delete_search(search_id: int, db_path=None) -> bool:
    with db.connect(db_path) as conn:
        conn.execute("DELETE FROM seen_jobs WHERE search_id = ?", (search_id,))
        return conn.execute("DELETE FROM searches WHERE id = ?", (search_id,)).rowcount > 0


def check_new(search_id: int | None = None, db_path=None, search=None) -> list[dict]:
    """Look for vacancies not reported before. One entry per saved search (all of them, or only `search_id`):
    {id, name, params, new_jobs: [Job], checked: <how many vacancies were looked at>}."""
    searches = [s for s in list_searches(db_path) if search_id in (None, s["id"])]
    if search_id is not None and not searches:
        raise WatchlistError(f"There is no saved search with id {search_id}.")
    results = []
    for item in searches:
        jobs = _run(item["params"], search)
        with db.connect(db_path) as conn:
            seen = {r[0] for r in conn.execute("SELECT job_id FROM seen_jobs WHERE search_id = ?", (item["id"],))}
            new = [j for j in jobs if j.id not in seen]
            conn.executemany("INSERT OR IGNORE INTO seen_jobs (search_id, job_id) VALUES (?, ?)",
                             [(item["id"], j.id) for j in new])
            conn.execute("UPDATE searches SET last_checked_at = ? WHERE id = ?",
                         (datetime.now(timezone.utc).isoformat(timespec="seconds"), item["id"]))
        results.append({"id": item["id"], "name": item["name"], "params": item["params"],
                        "new_jobs": new, "checked": len(jobs)})
    return results
