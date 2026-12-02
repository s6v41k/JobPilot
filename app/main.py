"""The web server: a small REST API plus a streaming chat endpoint.

Start it with:   python -m app.main        (then open http://127.0.0.1:8000)

Design rules (the demo must never crash):
  * every error is turned into a short JSON message {"error": "..."} - never a stack trace;
  * everything except the chat works WITHOUT the LLM (jobs, tracker, profile, health);
  * the chat streams Server-Sent Events: tokens and tool calls appear live in the UI.
"""
from __future__ import annotations

import json
import threading
from contextlib import asynccontextmanager
from typing import Any, Iterator, Literal

import httpx
import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import db
from app.agent.agent import Agent
from app.config import ROOT_DIR, get_settings
from app.cv import CVError, read_cv
from app.llm import LLMError
from app.matching import match_jobs
from app import demo, mapdata, preflight, warmup, watchlist
from app.agent import roles
from app.providers import forem_mirror
from app.providers.aggregator import search_all
from app.providers.base import JobQuery, ProviderError
from app.tools import TOOLS, call_tool
from app.tools.profile_tools import Profile, build_profile

WEB_DIR = ROOT_DIR / "web"

_refresher = forem_mirror.BackgroundRefresher()
_warmer = warmup.BackgroundWarmer()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """On start-up keep the local copy of the Le Forem data fresh (in the background, never blocking)."""
    if get_settings().auto_refresh:
        _refresher.start()
    _warmer.start()                 # load the model + read the system prompt before the first question
    yield
    _refresher.stop()
    _warmer.stop()


app = FastAPI(title="JobPilot", version="0.1", lifespan=lifespan)


# ------------------------------------------------------------------ error handling
@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    problems = "; ".join(f"{'.'.join(str(p) for p in e['loc'][1:]) or 'request'}: {e['msg']}" for e in exc.errors())
    return JSONResponse({"error": f"Invalid request - {problems}"}, status_code=422)


@app.exception_handler(HTTPException)
async def http_problem(request: Request, exc: HTTPException):
    return JSONResponse({"error": str(exc.detail)}, status_code=exc.status_code)


@app.exception_handler(Exception)
async def anything_else(request: Request, exc: Exception):
    # Last line of defence: the user sees a calm message, the details stay in the server console.
    print(f"[server error] {request.method} {request.url.path}: {type(exc).__name__}: {exc}")
    return JSONResponse({"error": "Something went wrong on the server. Please try again."}, status_code=500)


# ------------------------------------------------------------------------ Ollama
def _ollama_get(path: str) -> Any:
    """GET from the Ollama HTTP API with a short timeout. Raises httpx errors."""
    host = get_settings().ollama_host.rstrip("/")
    response = httpx.get(f"{host}{path}", timeout=3)
    response.raise_for_status()
    return response.json()


def installed_models() -> list[str] | None:
    """Names of the models installed in Ollama, or None when Ollama is not reachable."""
    try:
        return [m["name"] for m in _ollama_get("/api/tags").get("models", [])]
    except Exception:
        return None


def _has(models: list[str], wanted: str) -> bool:
    return any(m == wanted or m == f"{wanted}:latest" or m.split(":")[0] == wanted for m in models)


# ------------------------------------------------------------------------ agent
_agent: Agent | None = None
_chat_lock = threading.Lock()       # one chat at a time: the laptop can only run one model call anyway


def get_agent() -> Agent:
    global _agent
    if _agent is None:
        _agent = Agent()
    return _agent


# ----------------------------------------------------------------------- health
@app.get("/api/health")
def health() -> dict:
    """Everything the UI needs to show a friendly status bar (never raises)."""
    s = get_settings()
    result: dict[str, Any] = {"ok": True}

    models = installed_models()
    chat_model = roles.model_for("orchestrator")         # the model the chat agent really uses (see agents.yaml)
    try:
        version = _ollama_get("/api/version").get("version") if models is not None else None
    except Exception:
        version = None
    result["ollama"] = {
        "ok": models is not None, "host": s.ollama_host, "version": version,
        "message": None if models is not None else "Ollama is not running. Start the Ollama app to use the chat.",
    }
    result["models"] = {
        "chat": {"name": chat_model, "installed": _has(models, chat_model) if models is not None else None},
        "embed": {"name": s.embed_model, "installed": _has(models, s.embed_model) if models is not None else None},
        "installed": models or [],
    }
    try:
        with db.connect() as conn:
            result["database"] = {"ok": True, "applications": len(db.list_applications(conn)),
                                  "has_profile": db.load_profile(conn) is not None,
                                  "adzuna_used": db.budget_used(conn, "adzuna")}
    except Exception as e:
        result["database"] = {"ok": False, "message": f"Database problem ({type(e).__name__})"}
    result["adzuna"] = {"configured": s.adzuna_configured, "monthly_budget": s.adzuna_monthly_budget,
                        "used": result["database"].get("adzuna_used")}
    result["warm"] = dict(_warmer.state)
    result["agents"] = {"active": roles.active_name(), "problems": roles.problems(),
                        "models": {r: roles.model_for(r) for r in roles.ROLES}}
    try:
        result["vacancies"] = {**forem_mirror.info(), "message": _refresher.last_message}
    except Exception:
        result["vacancies"] = {"offers": 0, "refreshed_at": None, "age_hours": None, "message": "unknown"}
    result["ok"] = bool(result["ollama"]["ok"] and result["database"]["ok"])
    return result


# ------------------------------------------------------------------------- jobs
@app.get("/api/demo")
def demo_info() -> dict:
    """The scripted scenarios and which of them have a recording (for the demo panel in the chat)."""
    have = {rec["id"]: rec for rec in demo.list_recordings()}
    return {"scenarios": [{**vars(sc), "recording": have.get(sc.id)} for sc in demo.SCENARIOS]}


@app.get("/api/preflight")
def run_preflight(chat: bool = Query(False, description="also ask the real model one tiny question")) -> dict:
    """The same report as `python -m app.preflight`, for the 'System check' button in the Profile tab."""
    checks = preflight.run_checks(chat=chat)
    return {**preflight.summarize(checks), "checks": [vars(c) for c in checks]}


@app.get("/api/jobs")
def jobs(
    keywords: str = Query("", max_length=100),
    job_type: Literal["student", "part-time", "internship", "full-time"] | None = None,
    region: Literal["flanders", "wallonia", "brussels"] | None = None,
    city: str | None = Query(None, max_length=60),
    language: Literal["nl", "fr", "de", "en"] | None = None,
    experience_level: Literal["none", "junior", "medior", "senior"] | None = None,
    limit: int = Query(20, ge=1, le=50),
    match: bool = Query(False, description="add a match score for each vacancy (needs a profile)"),
) -> dict:
    """Search vacancies. No LLM involved; match scores use the embedding model only."""
    query = JobQuery(keywords=keywords, job_type=job_type, region=region, city=city or None, language=language,
                     experience_level=experience_level, limit=limit)
    outcome = search_all(query)
    rows = [j.to_row() for j in outcome.jobs]
    if match and rows:
        with db.connect() as conn:
            profile = db.load_profile(conn)
        if profile:
            scores = {m["job_id"]: m for m in match_jobs(rows, profile)}
            for row in rows:
                row["match"] = scores.get(row["id"])
    return {"count": len(rows), "data_source": outcome.data_source, "snapshot_date": outcome.snapshot_date,
            "notes": outcome.notes, "attribution": outcome.attribution, "jobs": rows}


@app.post("/api/refresh")
def refresh_vacancies() -> dict:
    """Download the latest Le Forem offers now (one bulk request). Keeps the old copy on failure."""
    try:
        count = forem_mirror.refresh()
    except ProviderError as e:
        raise HTTPException(503, str(e)) from None
    return {**forem_mirror.info(), "ok": True, "offers": count}


@app.get("/api/jobs/{job_id}")
def job_details(job_id: str) -> dict:
    result = call_tool("get_job_details", {"job_id": job_id})
    if not result["ok"]:
        raise HTTPException(404, result["error"])
    return result["data"]


class MatchRequest(BaseModel):
    job_ids: list[str] = Field(min_length=1, max_length=8)


@app.post("/api/match")
def match(request: MatchRequest) -> dict:
    result = call_tool("match_cv", {"job_ids": request.job_ids})
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    return result["data"]


@app.post("/api/tools/{name}")
def run_tool(name: str, arguments: dict[str, Any] | None = None) -> dict:
    """Run one agent tool directly (the UI uses it for buttons like 'draft letter').
    Always answers 200 with {"ok", "data", "error"}; the tool itself reports problems."""
    if name not in TOOLS:
        raise HTTPException(404, f"Unknown tool '{name}'. Available: {', '.join(TOOLS)}")
    return call_tool(name, arguments or {})


# ------------------------------------------------------------------------- chat
class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    reset: bool = Field(False, description="forget the conversation before answering")
    replay: str | None = Field(None, pattern=r"^[A-Za-z0-9_-]{1,40}$",
                               description="id of a recorded real run to play back instead of asking the model")


def sse(event: str, payload: dict) -> str:
    """One Server-Sent Event: 'event: name' + 'data: json' + blank line."""
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


def chat_stream(message: str, reset: bool, replay: str | None = None) -> Iterator[str]:
    if not _chat_lock.acquire(blocking=False):
        yield sse("error", {"type": "error", "message": "Another question is still being answered. "
                                                        "Please wait a moment."})
        return
    try:
        if replay:                               # demo safety net: a REAL recorded run, clearly labelled
            for event in demo.replay_events(demo.load_recording(replay)):
                yield sse(event["type"], event)
            return
        agent = get_agent()
        if reset:
            agent.reset()
        for event in agent.run(message):
            yield sse(event["type"], event)
    except FileNotFoundError as e:
        yield sse("error", {"type": "error", "message": str(e)})
    except Exception as e:                       # the agent already guards itself; this is the backstop
        yield sse("error", {"type": "error", "message": f"Something went wrong ({type(e).__name__}). Please try again."})
    finally:
        _chat_lock.release()


@app.post("/api/chat")
def chat(request: ChatRequest) -> StreamingResponse:
    """Stream the agent's work as Server-Sent Events:
    token / tool_call / tool_result / retract / error / done."""
    return StreamingResponse(chat_stream(request.message, request.reset, request.replay),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/chat/reset")
def chat_reset() -> dict:
    get_agent().reset()
    return {"ok": True}


# ---------------------------------------------------------------------- profile
@app.get("/api/profile")
def get_profile() -> dict:
    with db.connect() as conn:
        profile, cv_text = db.load_profile(conn), db.load_cv_text(conn)
    return {"profile": profile, "has_cv": bool(cv_text), "cv_chars": len(cv_text or ""),
            "cv_preview": (cv_text or "")[:400]}


@app.put("/api/profile")
def put_profile(profile: Profile) -> dict:
    """Save an edited profile (the UI lets the student correct what the model extracted)."""
    with db.connect() as conn:
        db.save_profile(conn, profile.model_dump())
    return {"ok": True, "profile": profile.model_dump()}


@app.post("/api/profile/cv")
async def upload_cv(file: UploadFile | None = File(None), text: str | None = Form(None)) -> dict:
    """Store the CV text (PDF or text file, or pasted text). Analysing it is a separate call."""
    try:
        if file is not None:
            cv_text = read_cv(await file.read(), file.filename or "")
        elif text and text.strip():
            cv_text = read_cv(text.encode("utf-8"), "pasted.txt")
        else:
            raise CVError("Upload a PDF or text file, or paste the CV text.")
    except CVError as e:
        raise HTTPException(400, str(e)) from None
    with db.connect() as conn:
        db.save_cv_text(conn, cv_text)
    return {"ok": True, "cv_chars": len(cv_text), "cv_preview": cv_text[:400]}


@app.post("/api/profile/analyze")
def analyze_cv() -> dict:
    """Ask the LLM to turn the stored CV text into a structured profile (takes up to a minute)."""
    with db.connect() as conn:
        cv_text = db.load_cv_text(conn)
    if not cv_text:
        raise HTTPException(400, "Upload your CV first.")
    try:
        profile = build_profile(cv_text)
    except LLMError as e:
        raise HTTPException(503, str(e)) from None
    with db.connect() as conn:
        db.save_profile(conn, profile.model_dump())
    return {"ok": True, "profile": profile.model_dump()}


# ----------------------------------------------------------------- applications
Status = Literal["interested", "applied", "interview", "offer", "rejected"]


class NewApplication(BaseModel):
    job_id: str
    status: Status = "interested"
    notes: str | None = Field(None, max_length=500)


class ApplicationChange(BaseModel):
    status: Status | None = None
    notes: str | None = Field(None, max_length=500)


@app.get("/api/applications")
def applications(status: Status | None = None) -> dict:
    with db.connect() as conn:
        rows = db.list_applications(conn, status)
    return {"count": len(rows), "applications": rows}


@app.post("/api/applications")
def add_application(item: NewApplication) -> dict:
    result = call_tool("save_application", item.model_dump())
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    return result["data"]


@app.patch("/api/applications/{job_id}")
def change_application(job_id: str, change: ApplicationChange) -> dict:
    with db.connect() as conn:
        current = next((a for a in db.list_applications(conn) if a["job_id"] == job_id), None)
    if current is None:
        raise HTTPException(404, f"'{job_id}' is not in the tracker.")
    result = call_tool("update_application_status",
                       {"job_id": job_id, "status": change.status or current["status"], "notes": change.notes})
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    return result["data"]


@app.delete("/api/applications/{job_id}")
def remove_application(job_id: str) -> dict:
    with db.connect() as conn:
        if not db.delete_application(conn, job_id):
            raise HTTPException(404, f"'{job_id}' is not in the tracker.")
    return {"ok": True}


# ------------------------------------------------------------------------ model
class ModelChange(BaseModel):
    model: str | None = Field(None, max_length=80)
    num_ctx: int | None = Field(None, ge=1024, le=32768)
    think: bool | None = None


def model_info() -> dict:
    s = get_settings()
    return {"model": s.ollama_model, "embed_model": s.embed_model, "num_ctx": s.num_ctx, "think": s.think,
            "installed": installed_models()}


# ----------------------------------------------------------------------- map
@app.get("/api/map")
def map_data(
    keywords: str = Query("", max_length=100),
    job_type: Literal["student", "part-time", "internship", "full-time"] | None = None,
    region: Literal["flanders", "wallonia", "brussels"] | None = None,
    city: str | None = Query(None, max_length=60),
    language: Literal["nl", "fr", "de", "en"] | None = None,
    limit: int = Query(300, ge=1, le=mapdata.MAX_POINTS),
) -> dict:
    """Vacancies with a position, for the Map tab. Only data on this computer: no live call, no Adzuna call."""
    query = JobQuery(keywords=keywords, job_type=job_type, region=region, city=city or None, language=language)
    return mapdata.map_points(query, limit=limit)


# ------------------------------------------------------------------ watchlist
class NewSearch(BaseModel):
    keywords: str = Field("", max_length=100)
    job_type: Literal["student", "part-time", "internship", "full-time"] | None = None
    region: Literal["flanders", "wallonia", "brussels"] | None = None
    city: str | None = Field(None, max_length=60)
    language: Literal["nl", "fr", "de", "en"] | None = None
    name: str | None = Field(None, max_length=80)


@app.get("/api/searches")
def saved_searches() -> dict:
    searches = watchlist.list_searches()
    return {"count": len(searches), "searches": searches}


@app.post("/api/searches")
def add_search(item: NewSearch) -> dict:
    result = call_tool("save_search", item.model_dump())
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    return result["data"]


@app.post("/api/searches/check")
def check_searches(search_id: int | None = Query(None, ge=1)) -> dict:
    """Look for vacancies not reported before (all saved searches, or one)."""
    result = call_tool("check_new_jobs", {"search_id": search_id})
    if not result["ok"]:
        raise HTTPException(404, result["error"])
    return result["data"]


@app.delete("/api/searches/{search_id}")
def remove_search(search_id: int) -> dict:
    if not watchlist.delete_search(search_id):
        raise HTTPException(404, f"There is no saved search with id {search_id}.")
    return {"deleted": search_id}


@app.get("/api/model")
def get_model() -> dict:
    return model_info()


@app.put("/api/model")
def put_model(change: ModelChange) -> dict:
    """Switch the chat model (or num_ctx / think) without restarting the server."""
    s = get_settings()
    if change.model:
        models = installed_models()
        if models is None:
            raise HTTPException(503, "Ollama is not running, so the model cannot be checked.")
        if not _has(models, change.model):
            raise HTTPException(400, f"The model '{change.model}' is not installed. "
                                     f"Install it with: ollama pull {change.model}")
        s.update(ollama_model=change.model)
        get_agent().model = None                # the chat agent follows the active team again
        _warmer.trigger()                       # load the new model in the background
    if change.num_ctx:
        s.update(num_ctx=change.num_ctx)
    if change.think is not None:
        s.update(think=change.think)
    return model_info()


# ------------------------------------------------------------------ agent teams
class AgentsChange(BaseModel):
    profile: str | None = Field(None, max_length=40, description="name of the team to use")
    overrides: dict[str, str | None] | None = Field(None, description="role -> model (null removes the override)")
    clear_overrides: bool = False


def agents_info() -> dict:
    return {**roles.describe(), "installed": installed_models()}


@app.get("/api/agents")
def get_agents() -> dict:
    """The teams from agents.yaml, the active one, and which model each role uses right now."""
    return agents_info()


@app.put("/api/agents")
def put_agents(change: AgentsChange) -> dict:
    """Choose a team and/or a model per role. Nothing is changed unless every model is installed."""
    s = get_settings()
    if change.profile is not None and change.profile not in roles.teams(s):
        raise HTTPException(400, f"There is no team '{change.profile}'. Available: {', '.join(roles.teams(s))}")
    overrides = {} if change.clear_overrides else dict(s.role_overrides)
    for role, model in (change.overrides or {}).items():
        if role not in roles.ROLES:
            raise HTTPException(400, f"Unknown role '{role}'. Roles: {', '.join(roles.ROLES)}")
        if model:
            overrides[role] = model.strip()
        else:
            overrides.pop(role, None)
    previous = (s.agent_profile, dict(s.role_overrides))
    s.update(agent_profile=change.profile if change.profile is not None else s.agent_profile, role_overrides=overrides)
    models = installed_models()
    problem = None
    if models is None:
        problem = (503, "Ollama is not running, so the models cannot be checked.")
    else:
        missing = [m for m in roles.models_in_use(s) if not _has(models, m)]
        if missing:
            problem = (400, "Not installed: " + ", ".join(missing) + ". Install with: "
                       + "; ".join(f"ollama pull {m}" for m in missing))
    if problem:
        s.update(agent_profile=previous[0], role_overrides=previous[1])         # nothing changed
        raise HTTPException(*problem)
    get_agent().model = None
    _warmer.trigger()                           # load the chat agent's model in the background
    return agents_info()


# ---------------------------------------------------------------------- privacy
@app.delete("/api/my-data")
def delete_my_data() -> dict:
    """GDPR button: remove CV, profile, applications and saved searches from this computer."""
    with db.connect() as conn:
        db.delete_user_data(conn)
    get_agent().reset()
    return {"ok": True, "message": "Your CV, profile and applications were deleted from this computer."}


# ------------------------------------------------------------------- static web
if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")


def main() -> None:
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, log_level="warning")


if __name__ == "__main__":
    print("JobPilot is running: open http://127.0.0.1:8000  (Ctrl+C to stop)")
    main()
