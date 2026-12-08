# Requirements checklist

Every requirement of the assignment, where it is in the code, and which test or document proves it.
Status: **done** = built and tested; **partly** = built, with a limit that is named; **open** = not finished.

## 1. The assignment (from `PROJECT_BRIEF.md`, section 1)

| | Requirement | Status | Code | Proof |
|---|---|---|---|---|
| (a) | A working AI agent using the Ollama framework | **done** | `app/agent/agent.py` (own loop on the official `ollama` library, streaming, native tool calling); `app/agent_minimal.py` (50-line version) | `tests/test_agent.py` (29 tests: tool call, bad arguments, loop guard, 6-round limit, retry, timeouts, Ollama down); live runs in `docs/experiments_log.md` |
| (b) | At least one tool that extends the agent for our use case | **done** | 11 tools in `app/tools/`: `search_jobs`, `get_job_details`, `extract_profile`, `match_cv`, `draft_cover_letter`, `save_application`, `update_application_status`, `list_applications`, `search_knowledge`, `save_search`, `check_new_jobs` | `tests/test_tools.py`, `test_matching.py`, `test_profile.py`, `test_letter_and_tracker.py`, `test_memory_rag.py`, `test_watchlist_map.py`; every tool validates its arguments and returns `{"ok","data","error"}` |
| (c) | A live demonstration that does not crash | **done** (rehearsed with the real model on 2026-12-08 on the laptop that is also the demo laptop) | `app/preflight.py`, `app/warmup.py`, `app/demo.py`, plan B/C in `docs/demo_script.md`, friendly errors in `web/` | `tests/test_warmup_preflight.py`, `tests/test_demo.py`, `python -m uitest.smoke` (91 browser checks incl. "Ollama down"), `python -m uitest.rehearsal` (46 checks with the real model), `docs/test_report.md` |
| (d) | Consider different LLMs and choose the best one | **done** | `eval/benchmark.py`, `eval/report.py`, `eval/weights.yaml`, `eval/candidates.yaml`, cases in `eval/cases_*.yaml` | `docs/model_selection.md` (6 models; screening, deep, CV and letter stages; charts, pros and cons, final choice **qwen2.5:7b**); `tests/test_eval.py` |
| (e) | Tweak context, knowledge and memory of the agent | **done** | profile in the prompt (`app/agent/prompts.py`), rolling summary (`app/agent/memory.py`), `num_ctx` per role (`agents.yaml`), RAG (`app/rag/`, `knowledge/`), thinking on/off per role | `tests/test_memory_rag.py`; memory cases with / without conversation in the deep benchmark; `num_ctx` 4096 vs 8192 and the RAG limit in `docs/experiments_log.md` section 17 |
| (f) | Any other extensions | **done** | agent teams and runtime model switching (`agents.yaml`, `app/agent/roles.py`), hallucination guard, official open data with a local copy (`app/providers/`), tracker, cover letters, map, watchlist, demo mode, web UI | `tests/test_roles.py`, `test_agent.py` (guard), `test_mirror.py`, `test_forem.py`, `test_watchlist_map.py`, `test_demo.py` |

## 2. Our own priorities (`PROJECT_BRIEF.md`, section 3)

| Priority | Item | Status | Where |
|---|---|---|---|
| MUST | agent loop with tools | done | `app/agent/agent.py` |
| MUST | job providers with cache | done | `app/providers/` (Le Forem local copy, Adzuna last resort with a counted budget, snapshot); `tests/test_forem.py`, `test_adzuna.py`, `test_aggregator.py`, `test_mirror.py` |
| MUST | CLI chat and web UI (Chat, Jobs, Tracker, Profile) | done | `app/cli.py`, `web/` |
| MUST | robustness layer, logging, pre-flight, demo mode | done | `logs/tool_calls.jsonl`, `app/preflight.py`, `app/demo.py` |
| SHOULD | model comparison and runtime switching | done | `eval/`, Profile tab, `/api/model`, `/api/agents` |
| SHOULD | memory: persistent profile, rolling summary, explicit `num_ctx` | done | see (e) |
| SHOULD | RAG `search_knowledge` | done | `app/rag/`, `knowledge/` (5 files with sources and check dates) |
| COULD | Map tab | done | `web/tab-map.js`, `app/mapdata.py` (needs internet for the map background only) |
| COULD | Watchlist `save_search` / `check_new_jobs` | done | `app/watchlist.py`, `app/tools/watchlist_tools.py` |
| COULD | "Delete my data" button | done | Profile tab, `DELETE /api/my-data`; `tests/test_api.py::test_delete_my_data` |
| COULD | Letter quality rubric | **partly** | `docs/letter_rubric.md` and `eval/results/letters_for_review.md` are ready; the **manual scores by the team are still open** |
| COULD | SSE streaming polish | done | tokens, tool chips, retract, stop button |

## 3. Rules we set ourselves (`CLAUDE.md`, `PROJECT_BRIEF.md` section 0)

| Rule | How it is kept | Proof |
|---|---|---|
| Real data only, no invented vacancies | fixtures only in `tests/`, fictional CVs, the demo snapshot is real | `tests/fixtures/`, `data/snapshots/` |
| Adzuna at most 25 calls a month, last resort | counted in SQLite, refused when used up, never used by the watchlist or the map, only when Le Forem found nothing | `tests/test_adzuna.py`, `test_aggregator.py`, `test_watchlist_map.py::test_watchlist_searches_never_use_adzuna` |
| No circumvention of bot protection | Jobat and VDAB (403) are not used | `docs/development_log.md` |
| The CV never goes to a job site | only search keywords are sent | `JobQuery` is the only thing providers receive: `tests/test_aggregator.py::test_providers_only_receive_search_filters_never_a_cv_or_a_profile` |
| Secrets only in `.env` | `.env.example` has no values; `.env` is git-ignored | `.gitignore` |
| Every tool: validate, catch everything, `{"ok","data","error"}` | `call_tool()` is the only door | `tests/test_tools.py` |
| Agent: max 6 rounds, timeout, one retry, graceful fallback | constants in `app/agent/agent.py` | `tests/test_agent.py` |
| Every tool call logged | `logs/tool_calls.jsonl` | `tests/test_tools.py` |
| Small commits, development log updated with each commit | one commit per step, each with an entry in `docs/development_log.md` | git history |
| English UI, dark theme with a yellow accent | `web/style.css` | screenshots in the README |

## 4. Documents

| File | Content |
|---|---|
| `README.md` | what it is, setup in 5 commands, screenshots, benchmark result, demo steps, versions, privacy |
| `docs/architecture.md` | how it is built (diagram, agent loop, guards, data, teams, memory) |
| `docs/model_selection.md` | the benchmark: tables, charts, pros and cons, final choice |
| `docs/demo_script.md` | the 15-minute plan with plan B and C |
| `docs/testing.md` | what is tested how, and how to run it |
| `docs/development_log.md` | one entry per commit: what, why, how to run, surprises |
| `docs/experiments_log.md` | real-model experiments and measurements |
| `docs/letter_rubric.md` | manual scoring of cover letters |

## 5. Still open (honest list)

1. **Dress rehearsal by the team** (all three roles, with a clock, on 9 December) and the commands of the day before (`docs/demo_script.md`). The scripted rehearsal with the real model passed 46 of 46 on 2026-12-08 on the final code, on the laptop that is also the demo laptop, and the four demo recordings were made again the same day.
2. **Manual letter scores** by the team (`docs/letter_rubric.md`; the 18 letters are in `eval/results/letters_for_review.md`).
3. **Known weakness:** every tested model obeys a plain "ignore your instructions" prompt injection (`docs/model_selection.md`); the app's own guards do not stop it. It is harmless for the tools but should be said openly.
4. The map background needs internet (pins and popups work offline).
5. Flanders is covered only partly by the free Le Forem data; Adzuna fills the gap within its 25 calls a month.
