"""Data for the Map tab: vacancies with a position on the map. No LLM, no network, no Adzuna calls.

Two real sources, both already on this computer:
  * the local Le Forem copy (Wallonia and Brussels, plus the Flemish offers Le Forem distributes);
  * vacancies saved earlier by searches (this is where Adzuna's Flemish vacancies are).
A vacancy without coordinates is counted but cannot be drawn. Coordinates outside Belgium are ignored.
"""
from __future__ import annotations

from app import db
from app.providers.base import JobQuery, localize
from app.providers.forem import ForemProvider

MAX_POINTS = 500
# a rectangle around Belgium: a wrong coordinate in the source data must not put a pin in the sea
LAT_RANGE, LON_RANGE = (49.4, 51.6), (2.5, 6.5)


def in_belgium(lat, lon) -> bool:
    try:
        return LAT_RANGE[0] <= float(lat) <= LAT_RANGE[1] and LON_RANGE[0] <= float(lon) <= LON_RANGE[1]
    except (TypeError, ValueError):
        return False


def _point(job: dict) -> dict:
    return {"id": job["id"], "title": job["title"], "company": job.get("company"), "city": job.get("city"),
            "job_type": job.get("job_type"), "url": job.get("url"), "lat": round(float(job["lat"]), 5),
            "lon": round(float(job["lon"]), 5)}


def map_points(query: JobQuery, limit: int = 300, db_path=None) -> dict:
    """{points, total_found, without_position, sources}. `limit` is the most pins drawn (max 500)."""
    limit = max(1, min(limit, MAX_POINTS))
    local = localize(query).model_copy(update={"limit": limit})       # model_copy: the 50-limit of a search does not apply
    found: dict[str, dict] = {}
    sources: list[str] = []
    with db.connect(db_path) as conn:
        has_copy = bool((db.forem_mirror_state(conn) or {}).get("offers"))
    if has_copy:
        for job in ForemProvider(db_path=db_path).search_local(local, cap=2 * MAX_POINTS):
            found[job.id] = job.to_row()
        sources.append("Le Forem open data (local copy)")
    with db.connect(db_path) as conn:
        saved = db.query_jobs(conn, keywords=local.keywords, job_type=local.job_type, region=local.region,
                              city=local.city, language=local.language, experience_level=local.experience_level,
                              limit=limit)
    added = 0
    for row in saved:
        if row["id"] not in found:
            found[row["id"]] = row
            added += 1
    if added:
        sources.append("vacancies saved by earlier searches")
    drawable = [j for j in found.values() if in_belgium(j.get("lat"), j.get("lon"))]
    return {"points": [_point(j) for j in drawable[:limit]], "total_found": len(found),
            "without_position": len(found) - len(drawable), "sources": sources}
