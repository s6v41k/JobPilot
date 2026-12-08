# JobPilot

A local, agent-first assistant that helps students find student jobs, part-time jobs, internships and full-time jobs in
Belgium. You chat with an AI agent that reads your CV, searches **real** vacancies, ranks them against your profile, writes short
motivation letters and tracks your applications. It runs completely on your own computer with [Ollama](https://ollama.com).

Final project of the course "Artificial Intelligence" (Thomas More Mechelen). Plan and decisions: [PROJECT_BRIEF.md](PROJECT_BRIEF.md).

| Jobs tab (filters, match score, letter) | Map tab (all of Belgium) |
|---|---|
| ![Jobs](docs/img/ui_jobs.png) | ![Map](docs/img/ui_map.png) |
| **Watchlist: only new vacancies** | **Tracker (kanban)** |
| ![Watchlist](docs/img/ui_watchlist.png) | ![Tracker](docs/img/ui_tracker.png) |

*Screenshots come from the automatic browser test (`python -m uitest.smoke`): real vacancies, a fictional student, a test database.*

## What the agent can do

The model decides by itself which tools to call and in which order (at most 6 rounds per question), and the chat shows every decision.

| Ask | The agent uses |
|---|---|
| "Find student jobs in Brussels and tell me which one fits my CV best" | `search_jobs` then `match_cv` |
| "Zoek een stage in Antwerpen" (Dutch, French, German and English work) | `search_jobs`, answers in your language |
| "Write a letter for the second one" (Dutch, French, German or English) | `draft_cover_letter` |
| "Save the first one and mark it as applied" | `save_application`, `update_application_status` |
| "How many hours can a student work?" | `search_knowledge` (our own source-cited knowledge files) |
| "Keep an eye on student jobs in Brussels" / "anything new?" | `save_search`, `check_new_jobs` |

Eleven tools in total, see [docs/architecture.md](docs/architecture.md). Answers are checked before you see them (and a two-step question such as "which one fits my CV" is finished even if the model stops halfway): a vacancy, link or score that
no tool returned is thrown away and the model must search (the hallucination guard).

## Setup (5 commands)

Needs Windows, Python 3.11, [Ollama](https://ollama.com/download) and about 8 GB of free RAM.

```powershell
git clone https://github.com/s6v41k/JobPilot.git; cd JobPilot
python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt
ollama pull qwen2.5:7b; ollama pull bge-m3
copy .env.example .env        # Adzuna keys are optional; the app works without them
.venv\Scripts\python -m app.main                  # then open http://127.0.0.1:8000
```

The first start downloads the current Le Forem vacancy list (about 24 000 offers, one request) so that searching is instant and works offline.
`.env.example` lists every setting (model, context size, timeouts ...).

## Everyday commands

```powershell
.venv\Scripts\python -m app.main            # web app (Chat, Jobs, Map, Tracker, Profile)
.venv\Scripts\python -m app.cli             # chat in the terminal
.venv\Scripts\python -m app.agent_minimal   # the 50-line agent (plan C for the demo)
.venv\Scripts\python -m app.preflight --chat  # is everything ready? green / yellow / red report
.venv\Scripts\python -m app.demo prepare    # the day before the demo: data, snapshot, warm-up, check
.venv\Scripts\python -m pytest              # all tests (~25 s, no model needed)
node --test tests/js/util.test.js           # the JavaScript helpers
.venv\Scripts\python -m uitest.smoke        # clicks through the whole web UI in a headless Edge (91 checks)
.venv\Scripts\python -m uitest.rehearsal --part 1  # demo rehearsal with the real model (parts 1-4, safe: works on a copy)
.venv\Scripts\python -m eval.benchmark screening   # model benchmark (hours, see docs/model_selection.md)
.venv\Scripts\python -m eval.report         # rebuilds the tables and charts
```

Which model does which job is set in [agents.yaml](agents.yaml) (teams) and in the Profile tab.

## Which language model? (benchmark result)

We compared six local models that support tool calling, in two stages (10 and 24 cases, repeated runs, one model in memory at a time, real vacancy data),
plus separate tests for reading CVs and writing letters. Full tables, charts, pros and cons: [docs/model_selection.md](docs/model_selection.md); test report: [docs/test_report.md](docs/test_report.md).

| Model | Memory | Stage 1 score (10 cases) | Stage 2 score (24 cases) | Multi-step chains (stage 1 / 2) | Avg time per case | Reads a CV alone |
|---|---|---|---|---|---|---|
| **`qwen2.5:7b` (chosen)** | 5.1 GB | 97.9 | **86.7** | 100 % / 67 % | 40 s / 51 s | **yes** (the only one) |
| `qwen3:8b` | 6.2 GB | 96.0 | 86.6 | 100 % / 75 % | 63 s / 66 s | no |
| `qwen3:4b-instruct` | 3.6 GB | **98.5** | 84.9 | 100 % / 58 % | 44 s / 48 s | no |
| `qwen3:8b` with "thinking" | 6.2 GB | - | 72.2 | - / 67 % | - / 214 s | - |
| `granite4:3b` | 2.7 GB | 75.6 | - | 50 % | 105 s | no |
| `llama3.2:3b` | 2.9 GB | 69.1 | - | **0 %** | 47 s | no |
| `granite4:7b-a1b-h` | 4.2 GB | 68.3 | - | **0 %** | 79 s | no |

"-" = the model did not go to stage 2. One page with method and limits: [docs/model_comparison.md](docs/model_comparison.md).

![scores](docs/img/deep_scores.png)

The three Qwen models are within noise of each other; **`qwen2.5:7b`** is the default because it had no timeouts, was always honest,
is the only model that fills a CV profile by itself, and one model for every job avoids slow model switching. The three others cannot finish a multi-step chain.
A model that "thinks" first was four times slower and not more accurate.

## Demo

The 15-minute plan, with plan B and C for everything that can go wrong, is in [docs/demo_script.md](docs/demo_script.md).
The app has a hidden Demo panel (open `http://127.0.0.1:8000/?demo=1`) with four scripted scenarios; a real recorded run can be replayed, always with a visible REPLAY label.

## Documentation

| | |
|---|---|
| [docs/architecture.md](docs/architecture.md) | how it is built: agent loop, guards, tools, data sources, teams, memory |
| [docs/model_comparison.md](docs/model_comparison.md) | one page: the model comparison table, method, limits |
| [docs/model_selection.md](docs/model_selection.md) | the benchmark and the choice of the model (full tables) |
| [docs/test_report.md](docs/test_report.md) | the whole application tested from a fresh clone, what the tests found |
| [docs/requirements_checklist.md](docs/requirements_checklist.md) | every requirement of the assignment -> code -> test |
| [docs/testing.md](docs/testing.md) | what is tested how |
| [docs/development_log.md](docs/development_log.md) | one entry per commit: what, why, surprises |
| [docs/experiments_log.md](docs/experiments_log.md) | measurements with the real models |
| [docs/demo_script.md](docs/demo_script.md) | the demo plan |

## Data sources and honesty

- **Real data only.** Vacancies come from the official open data of [Le Forem](https://www.odwb.be) (CC BY-SA 4.0; it also contains Flemish and Brussels offers),
  and, as a last resort when Le Forem finds nothing, from [Adzuna](https://developer.adzuna.com) (25 calls a month, counted in the database). If every live source fails the app shows
  a saved snapshot of real vacancies and says so (badge *Saved snapshot from <date>*). Nothing is invented; test data exists only in `tests/`.
- Flanders is only partly covered by the free data. Jobat and VDAB block scripts and we do not work around that.
- **Known weaknesses:** a small local model can still write a clumsy sentence; all tested models obey a plain "ignore your instructions" prompt injection
  (the app's tools cannot be abused by it, see `docs/model_selection.md`); the map background needs internet.
- The knowledge files in `knowledge/` name their sources and the date they were checked. Rules change: the agent tells students to confirm numbers with an official source.

## Versions used

- Ollama 0.40.19
- `ollama` Python library 0.6.3 (`requirements.txt` has the minimum)
- Python 3.11, FastAPI, SQLite, Vue 3 and Leaflet (both stored in `web/vendor/`, no internet needed for the page itself)

## Privacy

Everything runs locally. Your CV and profile are stored only in a SQLite file on your own computer. Only search keywords are sent to job sources,
never your CV or personal data. `.env`, logs and the database are git-ignored. The Profile tab has a *Delete my data* button.
