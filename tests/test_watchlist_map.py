"""Watchlist and map data. The vacancies here are TEST DATA (clearly fake ids and titles), used only in tests."""
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import db, mapdata, watchlist
from app.main import app
from app.providers.base import Job, JobQuery
from app.tools import call_tool


def job(n, **kw):
    base = dict(id=f"t:{n}", source="t", external_id=str(n), title=f"Test job {n}", company="TestCo", city="Gent",
                lat=51.05, lon=3.72)
    base.update(kw)
    return Job(**base)


class FakeSearch:
    """Stands in for search_all: returns the vacancies of the moment and records the arguments."""
    def __init__(self, *jobs):
        self.jobs, self.calls = list(jobs), []

    def __call__(self, query, **kwargs):
        self.calls.append((query, kwargs))
        return SimpleNamespace(jobs=list(self.jobs))


@pytest.fixture
def path(tmp_path):
    return tmp_path / "test.db"


# ---------------------------------------------------------------- watchlist logic
def test_saving_marks_current_vacancies_as_seen_so_only_new_ones_are_reported(path):
    search = FakeSearch(job(1), job(2))
    saved = watchlist.save_search({"keywords": "barista", "city": "Gent"}, db_path=path, search=search)
    assert saved["baseline"] == 2 and not saved["already_saved"] and saved["name"] == "barista, Gent"
    search.jobs.append(job(3))                                   # a new vacancy appears
    first = watchlist.check_new(db_path=path, search=search)
    assert [j.id for j in first[0]["new_jobs"]] == ["t:3"]
    again = watchlist.check_new(db_path=path, search=search)     # reported once, never twice
    assert again[0]["new_jobs"] == []


def test_the_same_filters_are_not_saved_twice_and_empty_values_are_ignored(path):
    search = FakeSearch(job(1))
    one = watchlist.save_search({"keywords": "  barista ", "city": None, "region": ""}, db_path=path, search=search)
    two = watchlist.save_search({"keywords": "barista"}, db_path=path, search=search)
    assert two["already_saved"] and two["id"] == one["id"] and len(watchlist.list_searches(path)) == 1


def test_watchlist_searches_never_use_adzuna(path):
    search = FakeSearch(job(1))
    watchlist.save_search({"keywords": "x"}, db_path=path, search=search)
    watchlist.check_new(db_path=path, search=search)
    assert search.calls and all(kw == {"allow_adzuna": False} for _, kw in search.calls)


def test_watchlist_limits_and_errors(path, monkeypatch):
    search = FakeSearch()
    with pytest.raises(ValueError):
        watchlist.save_search({"job_type": "astronaut"}, db_path=path, search=search)      # invalid filter value
    with pytest.raises(watchlist.WatchlistError):
        watchlist.check_new(99, db_path=path, search=search)
    monkeypatch.setattr(watchlist, "MAX_SEARCHES", 2)
    watchlist.save_search({"keywords": "a"}, db_path=path, search=search)
    watchlist.save_search({"keywords": "b"}, db_path=path, search=search)
    with pytest.raises(watchlist.WatchlistError):
        watchlist.save_search({"keywords": "c"}, db_path=path, search=search)
    assert watchlist.delete_search(1, path) and not watchlist.delete_search(1, path)
    assert [s["name"] for s in watchlist.list_searches(path)] == ["b"]


def test_checking_one_search_only_touches_that_search(path):
    search = FakeSearch(job(1))
    a = watchlist.save_search({"keywords": "a"}, db_path=path, search=search)
    watchlist.save_search({"keywords": "b"}, db_path=path, search=search)
    search.jobs.append(job(2))
    result = watchlist.check_new(a["id"], db_path=path, search=search)
    assert len(result) == 1 and [j.id for j in result[0]["new_jobs"]] == ["t:2"]
    other = watchlist.check_new(db_path=path, search=search)       # the other search still has t:2 unseen
    assert [len(r["new_jobs"]) for r in other] == [0, 1]


# ------------------------------------------------------------------------- tools
@pytest.fixture
def tools_db(path, monkeypatch):
    """The tools use the default database: point it at a temporary file and fake the search."""
    monkeypatch.setattr("app.config.Settings.db_file", property(lambda self: path))
    search = FakeSearch(job(1))
    monkeypatch.setattr(watchlist, "search_all", search)
    return search


def test_save_search_and_check_new_jobs_tools(tools_db):
    saved = call_tool("save_search", {"keywords": "barista", "city": "Gent"})
    assert saved["ok"] and saved["data"]["saved_search"]["name"] == "barista, Gent"
    assert "1 vacancies exist now" in saved["data"]["message"]
    tools_db.jobs.append(job(2, title="Brand new barista"))
    found = call_tool("check_new_jobs", {})
    assert found["ok"] and found["data"]["count"] == 1
    assert found["data"]["jobs"][0]["title"] == "Brand new barista"          # shaped like search_jobs: shown as a card
    assert found["data"]["searches"][0]["new"] == 1


def test_check_new_jobs_without_searches_and_with_a_wrong_id(tools_db):
    empty = call_tool("check_new_jobs", {})
    assert empty["ok"] and empty["data"]["count"] == 0 and "no saved searches" in empty["data"]["message"]
    call_tool("save_search", {"keywords": "x"})
    wrong = call_tool("check_new_jobs", {"search_id": 99})
    assert not wrong["ok"] and "no saved search" in wrong["error"]
    assert not call_tool("save_search", {"job_type": "astronaut"})["ok"]


# ----------------------------------------------------------------------- map data
def put_jobs(path, *jobs):
    with db.connect(path) as conn:
        for j in jobs:
            db.upsert_job(conn, j.to_row())


def test_map_points_use_saved_vacancies_and_skip_bad_coordinates(path):
    put_jobs(path, job(1), job(2, city="Liège", lat=50.63, lon=5.57), job(3, lat=None, lon=None),
             job(4, lat=48.85, lon=2.35),                                      # Paris: not Belgium
             job(5, lat=0.0, lon=0.0))                                        # the classic "0,0" mistake
    data = mapdata.map_points(JobQuery(), db_path=path)
    assert sorted(p["id"] for p in data["points"]) == ["t:1", "t:2"]
    assert data["total_found"] == 5 and data["without_position"] == 3
    assert "vacancies saved by earlier searches" in data["sources"]
    assert set(data["points"][0]) == {"id", "title", "company", "city", "job_type", "url", "lat", "lon"}


def test_map_points_follow_the_filters_and_the_limit(path):
    put_jobs(path, job(1, title="Barista Gent"), job(2, title="Waiter Liège", city="Liège", region="wallonia"),
             job(3, title="Barista again"))
    assert [p["id"] for p in mapdata.map_points(JobQuery(keywords="waiter"), db_path=path)["points"]] == ["t:2"]
    assert [p["id"] for p in mapdata.map_points(JobQuery(region="wallonia"), db_path=path)["points"]] == ["t:2"]
    assert len(mapdata.map_points(JobQuery(), limit=2, db_path=path)["points"]) == 2


def test_in_belgium():
    assert mapdata.in_belgium(51.2, 4.4) and not mapdata.in_belgium(0, 0) and not mapdata.in_belgium("x", None)


# ---------------------------------------------------------------------------- API
@pytest.fixture
def client(tools_db):
    return TestClient(app)


def test_searches_api_roundtrip(client, tools_db):
    created = client.post("/api/searches", json={"keywords": "barista", "city": "Gent"})
    assert created.status_code == 200 and created.json()["saved_search"]["id"] == 1
    listed = client.get("/api/searches").json()
    assert listed["count"] == 1 and listed["searches"][0]["params"] == {"keywords": "barista", "city": "Gent"}
    tools_db.jobs.append(job(2))
    checked = client.post("/api/searches/check").json()
    assert checked["count"] == 1 and checked["jobs"][0]["id"] == "t:2"
    assert client.delete("/api/searches/1").json() == {"deleted": 1}
    assert client.delete("/api/searches/1").status_code == 404
    assert client.post("/api/searches/check?search_id=7").status_code == 404
    assert client.post("/api/searches", json={"job_type": "astronaut"}).status_code == 422


def test_map_api(client, path):
    put_jobs(path, job(1), job(2, lat=None, lon=None))
    body = client.get("/api/map?limit=10").json()
    assert [p["id"] for p in body["points"]] == ["t:1"] and body["without_position"] == 1
    assert client.get("/api/map?limit=9999").status_code == 422
    assert client.get("/api/map?region=mars").status_code == 422


# ------------------------------------------------- map data from the local Le Forem copy
def load_copy(path, records):
    with db.connect(path) as conn:
        db.forem_replace_all(conn, records)


def real_records():
    """The saved real Le Forem snapshot (108 offers, 2026-11-27) used as a fixture, like in test_mirror.py."""
    from pathlib import Path
    file = Path(__file__).parent.parent / "data" / "snapshots" / "forem_2026-11-27.json"
    return json.loads(file.read_text(encoding="utf-8"))["results"]


def test_map_points_come_from_the_local_forem_copy(path, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "today_override", "2026-11-27")
    load_copy(path, real_records())
    data = mapdata.map_points(JobQuery(), limit=200, db_path=path)
    assert len(data["points"]) > 50 and "Le Forem open data (local copy)" in data["sources"]
    assert all(mapdata.in_belgium(p["lat"], p["lon"]) for p in data["points"])
    brussels = mapdata.map_points(JobQuery(region="brussels"), limit=200, db_path=path)
    assert 0 < len(brussels["points"]) < len(data["points"])


def test_the_map_can_show_more_than_the_200_vacancies_a_normal_search_returns(path, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "today_override", "2026-11-27")
    base = next(r for r in real_records() if r.get("lieuxtravailgeo"))
    records = [{**base, "numerooffreforem": str(900000 + i), "titreoffre": f"Test offer {i}"} for i in range(260)]   # TEST DATA copies
    load_copy(path, records)
    assert len(mapdata.map_points(JobQuery(), limit=300, db_path=path)["points"]) == 260
    from app.providers.forem import ForemProvider
    assert len(ForemProvider(db_path=path).search_local(JobQuery(limit=50))) == 50          # an ordinary search is unchanged
