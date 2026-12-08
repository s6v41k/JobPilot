# Development log

A diary of how JobPilot is built: **one entry per commit**, newest at the bottom.
Each entry answers four questions: *what* was built, *why* it was built that way, *how to run and test it*,
and *what surprised us*. Real-model measurements live in [experiments_log.md](experiments_log.md),
test details in [testing.md](testing.md).

## Plan and progress

| # | Commit | Status |
|---|---|---|
| 1 | Skeleton, config, brief | done |
| 2 | SQLite storage | done |
| 3 | Adzuna provider (last resort, 25 calls/month) | done |
| 4 | Le Forem open-data provider | done |
| 5 | Tool registry, `search_jobs`, multi-source search | done |
| 6 | Agent loop, CLI chat, minimal agent | done |
| 7 | CV reading, `extract_profile` | done |
| 8 | `get_job_details`, `match_cv` | done |
| 9 | Cover letters, application tracker | done |
| 10 | FastAPI: REST + streaming chat | done |
| 10b | Local copy of the Forem dataset (daily quota problem) | done, live download verified 29 Nov |
| 11 | Web UI: Chat with tool trace | done |
| 12 | Web UI: Jobs, Tracker, Profile - **MVP (target 10 Dec)** | done (27 Nov) |
| 13 | Pre-flight check and model warm-up | done |
| 13b | Demo mode: prepare data, record/replay real runs, demo script | done |
| 14 | Agent teams: one model per job, runtime switching | done |
| 15 | Benchmark (two stages) and model selection | done (final model: qwen2.5:7b); manual letter scores by the team still open |
| 16 | Memory (rolling summary, `num_ctx`) and RAG knowledge tool | done |
| 17 | Map and watchlist | done |
| 18 | README, final docs, polish | done |
| 19 | Full demo rehearsal with the real model | done |
| 20 | First review round (German, demo link, incomplete-data note) | done |
| 21 | Second review round (real CV, ranking, filter, German letters, tracker) | done |
| 22 | Full test from a fresh clone, chain-completion guard | done |
| 23 | Final check before the demo (script without slides, cleanup, faster S1) | done |

## Architecture at a glance

```
 user ──> CLI / Web UI ──> Agent loop (app/agent) ──> Ollama (local LLM)
                               │   ▲
                  tool calls   ▼   │ results {"ok","data","error"}
                          call_tool()  (validate, time out, never raise, log)
                               │
     ┌──────────────┬──────────┼─────────────┬───────────────┐
 search_jobs   get_job_details  match_cv   extract_profile  draft_cover_letter / tracker
     │                                        │
 providers: Le Forem (live) -> Adzuna (budget) -> saved jobs -> real snapshot
                         SQLite (data/jobpilot.db): jobs, cache, profile, applications, embeddings
```
Everything runs on the student's own computer. Only search keywords leave it (to Le Forem / Adzuna).

---

## Commit 1 - Skeleton, config, brief (`e9040c5`)
**What:** repo layout, `PROJECT_BRIEF.md` (with a section 0 listing team decisions that override the original brief),
`app/config.py`, `.env.example`, `requirements.txt`, pytest setup.
**Why:** one `Settings` object that can be changed at runtime (model, `num_ctx`) is what makes "switch model in the UI"
possible later. Secrets only in `.env` (git-ignored).
**Run:** `.venv\Scripts\python -m pytest`.

## Commit 2 - SQLite storage (`f1c4729`)
**What:** `app/db.py`: tables for vacancies, HTTP cache, profile (one row), applications, saved searches and the monthly API budget.
Plain `sqlite3`, no ORM; a fresh connection per call (FastAPI uses several threads).
**Why:** a student can read every query. "Delete my data" removes personal tables but keeps public vacancies.

## Commit 3 - Adzuna provider (`a0b906f`)
**What:** `JobProvider` interface and `Job` model (`providers/base.py`), response cache with secrets stripped from keys,
Adzuna client that goes **cache -> budget check -> one HTTP call**.
**Why:** the free key allows only 25 calls a month, so the budget is counted in SQLite and tests never touch the real API.
**Surprise:** one real call showed Adzuna cuts descriptions to 500 characters and 10 of 50 adverts have no location.
The advert type is guessed with keyword rules; "Backstage" and "Dringend studenten gezocht" taught us word boundaries and title rules.

## Commit 4 - Le Forem open data (`f91395d`)
**What:** `providers/forem.py` queries the official open-data portal of Wallonia-Brussels, plus a polite `RateLimiter`.
**Why:** Jobat and VDAB refuse scripts (HTTP 403) and we decided not to circumvent that; Actiris has no API. Searching for an
*official* source found a dataset of ~25 000 live offers (licence CC BY-SA 4.0), which also contains Flemish and Brussels offers.
**Surprises:** the dataset includes expired offers (always filter on the end date); internships are signed on the student
contract, so "student contract" must not override "internship"; no free-text descriptions exist.
**Run:** the live data needs no key. A real snapshot is saved in `data/snapshots/`.

## Commit 5 - Tool registry and `search_jobs` (`20c9354`)
**What:** `app/tools/__init__.py`: the single door `call_tool()` (validate arguments, time limit, catches *every* exception,
logs to `logs/tool_calls.jsonl`). `providers/aggregator.py`: Forem -> Adzuna (only if fewer than 5 results) -> saved jobs -> real snapshot,
each labelled `live | cached | snapshot`. English keywords are also searched in Dutch/French.
**Why:** small models need simple schemas and clear errors; the fallback chain keeps the demo alive without internet.

## Commit 6 - Agent loop and CLI (`d2be62b`)
**What:** `app/agent/agent.py` (streaming tool-calling loop: max 6 rounds, one retry, friendly errors, loop guards, text-form
tool calls), `prompts.py`, `cli.py`, and `agent_minimal.py` (50 lines, safe fallback for the demo).
**Run:** `.venv\Scripts\python -m app.cli` (commands `/reset`, `/model NAME`, `/quit`).
**Surprise:** on the second question the model **invented a vacancy with a link** because the chat history had no tool calls in it.
Two fixes: history keeps compact tool calls, and every answer is checked - links/ids that no tool returned make the answer
be discarded (`retract` event) and the model must search. See experiments log, section 3.

## Commit 7 - CV and profile (`27a3a30`)
**What:** `app/cv.py` reads PDF/text (clear errors for scans, passwords, binaries), `app/llm.py` gets structured JSON answers
(schema, one repair retry), `extract_profile` tool. Two **fictional** CVs in `data/sample_cvs/`.
**Why:** the tool takes no text argument: it uses the CV already uploaded, because small models copy long text badly.
**Surprise:** the model left skills/languages empty; a plain-text fallback that reads the "Skills/Languages" sections fixed it.

## Commit 8 - `get_job_details` and `match_cv` (`1875e28`, follow-ups `c177cd3`, `831273a`)
**What:** score 0-100 from three explainable signals: text similarity (bge-m3 embeddings, cached), skills overlap (EN/NL/FR
vocabulary in `app/skills.py`) and language fit (important in Belgium). Several ids per call. Works without embeddings.
**Why not an LLM?** it would add ~40 s per vacancy on this CPU, and a formula always gives the same answer.
**Surprises:** calibrated on 108 real vacancies; first scale was too generous. Small models invented scores ("85/100") and
bracketed ids "(123)" - the hallucination guard now checks those too.
Mistake worth remembering: a commit was pushed with one failing test because the shell chain checked `tail`, not `pytest`. Fixed in `831273a`.

## Docs commit (`4405312`)
`docs/experiments_log.md`, `docs/testing.md` and `eval/run_scenario.py` (reproducible live runs saved as JSON).

## Commit 9 - Cover letters and tracker (`27b93e8`)
**What:** `draft_cover_letter` (about 130-150 words, language of the vacancy, three tones) and the tracker tools
`save_application`, `update_application_status`, `list_applications` (interested / applied / interview / offer / rejected).
**Why checks live in code, not only in the prompt:** reading real letters showed four defects (placeholders, greeting the
candidate, English greeting in a French letter, an invented university). Each is now detected and the model gets one repair
retry with precise feedback.
**Run:** `python -m eval.run_scenario --model qwen2.5:7b` for the search+match scenario; letters are tested live as in experiments log section 8.

## Commit 10 - FastAPI server (this commit)
**What:** `app/main.py` - REST API and the streaming chat.

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Ollama, models, database, Adzuna budget - the UI status bar; answers even when Ollama is down |
| `GET /api/jobs` | search with filters, **no LLM**; optional `match=true` adds a match score per vacancy |
| `GET /api/jobs/{id}`, `POST /api/match`, `POST /api/tools/{name}` | details, scores, and any agent tool as a button action |
| `POST /api/chat` | **Server-Sent Events**: `token`, `tool_call`, `tool_result`, `retract`, `error`, `done` |
| `GET/PUT /api/profile`, `POST /api/profile/cv`, `POST /api/profile/analyze` | CV upload (PDF/text/pasted), analysis, manual edits |
| `GET/POST/PATCH/DELETE /api/applications` | tracker |
| `GET/PUT /api/model` | switch model, `num_ctx`, `think` at runtime (checks the model is installed) |
| `DELETE /api/my-data` | GDPR button |

**Why these choices**
- Every error becomes `{"error": "short human sentence"}`; there is a catch-all handler, so the UI never sees a stack trace.
- Only one chat runs at a time (the CPU can run one model call anyway); a second request gets a polite message, not a hang.
- The UI can call any agent tool directly (`/api/tools/...`) so buttons use the same validated door as the agent.
- Server binds to `127.0.0.1` only: nothing is exposed to the network.

**Run:** `.venv\Scripts\python -m app.main`, open http://127.0.0.1:8000 (a placeholder page until commit 11).
**Test:** `tests/test_api.py` (26 tests, fake Ollama, no internet). Also checked by hand: health, jobs, SSE chat with the real model.

**Surprises (important for the demo)**
1. **Le Forem's portal has a daily quota of 10 000 anonymous requests per IP** (error 10005, resets 00:00 UTC). We exhausted it
   during development although we made far fewer calls ourselves, so the quota is shared with other users of our network.
   -> next commit mirrors the whole dataset locally (one bulk download instead of many small queries).
2. A failed Forem call made the aggregator spend a **real Adzuna call** (2 of 25 used so far). Rule tightened: Adzuna is only
   tried when Forem found nothing or failed - never because "only a few" results came back.
3. A budget counter lives in the database file, so tests that use a temporary database do not see the real count. For now: do not
   run live searches against temporary databases while Forem is unavailable.

## Commit 10b - Local copy of the Le Forem dataset (this commit)
**What:** `app/providers/forem_mirror.py` downloads **all current offers in one request** (the portal's `exports/json`
endpoint) into the table `forem_offers`; `ForemProvider` now searches that local copy and only falls back to the live API
when no copy exists yet. The server refreshes the copy in a background thread at start-up and then every hour if it is older than 6 h.
**Why:** the portal allows 10 000 anonymous requests per day per address and we ran into it (see commit 10). Searching locally is
also faster (about 150 ms over 25 000 offers, measured), works offline during the demo and does not bother the portal.
**How it behaves**
- Search words must *start* a word of the title or occupation ("serveur" finds "Serveurs", "erveur" does not); accents and case are ignored.
- City names work in NL/FR/EN (`Antwerp` = `Anvers` = `Antwerpen`); `Brussels` is the whole region.
- Expired offers are filtered at query time, so the copy never shows yesterday's offers.
- A failed download keeps the old copy. A copy older than 24 h is labelled `cached` with a note ("last refreshed 30 hours ago").
- User text is cleaned of SQL wildcards (`%`, `_`) and passed as parameters: it can never act as a pattern or as SQL.
**Run:** `.venv\Scripts\python -m app.providers.forem_mirror` (download now), or just start the server. `/api/health` shows
`vacancies: {offers, age_hours}`; `POST /api/refresh` triggers a download.
**Test:** `tests/test_mirror.py` (22 tests) uses the **real** 108-offer snapshot as the "downloaded dataset".
**Verified live on 2026-11-29 (the portal quota had reset):** `python -m app.providers.forem_mirror` downloaded **24 834 offers in one request**; a search over the full list takes 65-75 ms
(student jobs in Brussels, internships in Antwerp and student jobs in Liege all returned results). Flanders is covered thinly by this source: "waiter in Leuven" and "cashier in Gent" found nothing
(a real limit of the open data; the aggregator then falls back to Adzuna).

## Commit 11 - Web UI: the Chat tab (this commit)
**What:** `web/` - Vue 3 without a build step. Dark theme, yellow accent, English UI.
- **Chat** streams the answer word by word and shows what the agent decides: a chip per tool call (running / ok / failed with its duration),
  a collapsible **tool trace** with the arguments, and a "thinking... 12 s" indicator (a local model can take minutes, so silence would look like a crash).
- **Vacancy cards, match scores and cover letters are built from the tool results, not from the model's text.** They are therefore always correct
  (real titles, links, scores), sorted by score, with matched skills in green and missing ones struck through. Save puts a card into the tracker.
- A data badge ("Live data" / "Cached real data" / "Saved snapshot from ...") and the licence attribution are shown under every answer.
- Status bar: Ollama state + active model, size and age of the local vacancy list. Friendly banners for: server not reachable, Ollama not running,
  model not installed, vacancy list still downloading. Stop button, New chat, copy button for letters, suggestions in four languages.
- The other tabs exist but say "next step" (commit 12).
**Why**
- **Vue is downloaded into `web/vendor/` instead of loaded from a CDN** (v3.5.46, MIT licence). The demo may run without internet; with a CDN the page would be empty.
- `web/util.js` holds the pure logic (safe Markdown, SSE parsing, formatters) so it can be tested with Node without a browser.
- Markdown is *escaped first* and only a few patterns become tags; only `http(s)` links are allowed - a model answer can never inject HTML or `javascript:` links.
**Run:** `.venv\Scripts\python -m app.main`, open http://127.0.0.1:8000.
**Test (three layers):**
1. `node --test tests/js/util.test.js` - 11 tests of the helpers (also run by pytest if Node is installed);
2. `tests/test_web.py` - assets exist, the page needs no internet, every `/api/...` path used by `app.js` exists on the server;
3. **`python -m uitest.smoke`** - drives a real headless Edge: types a question, waits for streaming, checks chips, cards, scores, trace, Save, letter,
   tabs, New chat, phone width, and the "Ollama is down" state (25 checks, screenshots in `eval/results/ui/`). It uses `uitest/scripted_server.py`: the
   real server and tools with real vacancies from the snapshot, but a scripted "model", so it finishes in about 30 s. Run it before every rehearsal.
**Surprises**
- A first run showed *no scores and no answer* - not a UI bug: the scripted search had not saved the vacancies, so `match_cv` correctly said "unknown id".
  The UI showed the failed chip and the error calmly instead of breaking.
- Scrollbars and the textarea were light-grey on the dark theme until `color-scheme: dark` was added.

## Commit 12 - Jobs, Tracker and Profile tabs: the MVP (this commit)
**What:** the three remaining tabs, each in its own file (`web/tab-jobs.js`, `tab-tracker.js`, `tab-profile.js`) plus the shared vacancy card (`web/components.js`).
- **Jobs** - filters (keywords, type, region, city, language, 20/50 results), vacancy cards with *Details*, *Letter* and *Save*, optional **"Match with my CV"** scores
  (cards re-sort by score), data badge + attribution, a helpful message when nothing is found. **Works without the LLM**: only the optional match score uses the
  embedding model, and without it the score falls back to skills + language. The *Letter* button opens a dialog (language, tone, copy).
- **Tracker** - a kanban board with the five statuses (interested / applied / interview / offer / rejected): change the status in a drop-down, add a note, remove, open the ad.
- **Profile** - CV upload (PDF / text file / pasted text) and *Analyze my CV*; the extracted profile is shown in an **editable form** (one item per line); model picker
  (installed models, context size, thinking on/off) that takes effect immediately; "Refresh now" for the local vacancy list; a two-step **Delete my data** button.
- Toasts (floating, fade away) confirm actions; banners at the top are only for states that last (server down, Ollama off, model missing, list downloading).
**Why it is built like this:** one vacancy card component is used by the chat and by the Jobs tab, so a card always looks and behaves the same. Tabs refresh themselves
when opened (so a vacancy saved in the chat appears in the Tracker at once). Every API path used by the JavaScript is checked against the real server routes in a test.
**Run:** `.venv\Scripts\python -m app.main` and open http://127.0.0.1:8000.
**Tests:** 13 Node tests, 237 Python tests, and **54 browser checks** (`python -m uitest.smoke`) covering chat, Jobs filters / match / details / letter dialog, Tracker moves / notes / remove,
Profile edit / paste CV / analyze / switch model / refresh / delete, phone width and the "Ollama is down" state.

**First end-to-end run with a REAL model in the browser (MVP check, 2026-11-27)** - real server, `qwen2.5:7b`, vacancy list seeded from the real snapshot, fictional CV:
*"Find student jobs in Brussels and tell me which one fits my CV best"* -> `search_jobs` (37 ms) -> `match_cv` with **all 5** ids (5.2 s) -> correct, grounded answer
(best: "Serveur - Job etudiant", 85/100, a real score), 5 cards sorted by score, source line shown, no retraction, no error. **Total 222 s** at 5.1 tokens/s.
It works, but **speed is now the main risk for the demo**; commits 13-15 deal with it (warm model, scripted demo scenarios, smaller models, iGPU test).

**Surprises**
- The first UI test run failed on several checks. Two were real *design* problems, found by looking at the screenshots (not by the checks): buttons wrapped onto two lines in narrow cards,
  and confirmations piled up as banners and pushed the page down. Fixed (wider cards, toasts).
- The others were wrong assumptions in the test (a vacancy was already tracked from the chat test; the first `input` of the Profile tab is the hidden file picker).
- Quota reminder: the live Forem download could still not be verified today; the local list in this test was seeded from the saved snapshot.

## Commit 13 - Pre-flight check and model warm-up (this commit)
**What**
- `python -m app.preflight` prints a green / yellow / red report: Python, packages, web files, database, vacancy data (and its age), a real search from the local list,
  Adzuna keys and budget, CV profile, port 8000, Ollama, chat model installed, **tool-calling support** (asked from Ollama's `/api/show`), embedding model.
  `--chat` also loads the model and asks it one question (measures the cold start); `--json` for scripts. Exit code 1 if anything *failed*.
  Meaning: **ok** fine, **warn** works but degraded (the app has a fallback), **fail** must be fixed, **skip** not tested. Every red/yellow line says how to fix it.
  If Ollama is down, the checks that need it are *skipped* (one red line, not five) and the others still run. A crashing check becomes a red line, never a crash.
- The same report is available in the web UI: **Profile -> System check** (`GET /api/preflight`).
- **Warm-up** (`app/warmup.py`): when the server starts, a background thread loads the chat model, makes it read the *real* system prompt and tool list once (Ollama keeps that
  prefix cached) and loads the embedding model; a light ping every 15 min keeps them in memory. Switching the model in the UI warms the new one. The status bar shows
  "qwen2.5:7b - loading..." until it is ready, and `/api/health` reports the state.
**Why:** the audience should never watch the first question pay for loading the model. Measured (qwen2.5:7b, simple question, tools list included):

| | first question |
|---|---|
| cold (model not in memory) | **91.2 s** |
| after warm-up | **4.9 s** |

(the warm-up itself takes ~94 s, but it happens before anyone asks anything.)
**Two things found on the way**
1. `localhost` costs **~2 s per new connection** on this Windows machine (IPv6 is tried first, then IPv4): 2055 ms vs 25 ms for `127.0.0.1`. It slowed every health poll of the UI and the first
   request to Ollama. `localhost` is now replaced by `127.0.0.1` when the settings are loaded (no change to `.env` needed).
2. The system prompt + 10 tool schemas are now **~2000 tokens**. That is what the warm-up caches, and also a reason for commit 14: an agent role should only see the tools it needs.
**Also:** the pre-flight showed Adzuna at **4/25 calls used**, not 2 as we thought: earlier live experiments, before the rule "only when Forem finds nothing", spent two more. 21 left.
**Run:** `.venv\Scripts\python -m app.preflight` (add `--chat` before a rehearsal). **Test:** `tests/test_warmup_preflight.py` (18 tests, fake Ollama - no test ever loads a model),
plus 3 API tests, and 2 new browser checks (the System check panel).

## Commit 13b - Demo mode (this commit)
**What**
- `python -m app.demo prepare` - the routine for the day before: download the current vacancies (one request), save a fresh **real snapshot** as the offline safety net,
  load and warm the model, run the pre-flight check.
- **Recordings**: `python -m app.demo record --scenario S1` runs a scripted question with the **real model** and saves every token, tool call and tool result with its timing
  (`data/demo_recordings/S1.json`). `--offline` records from the saved snapshot (no internet, no Adzuna call).
- **Replay**: the chat can play a recording back instead of asking the model (`POST /api/chat` with `replay`). Long waits are shortened (a 2-minute run takes ~15 s) but nothing else changes, and the
  page **always** shows a yellow label: *"REPLAY of a real recording from 27 Nov 2026 - qwen2.5:7b, it took 122 s originally. Data: ..."*. The vacancies of the recording are stored locally, so *Save* still works.
- A **Demo panel** in the chat (button *Demo*): the four scripted scenarios with *Run live* and *Replay*.
- `docs/demo_script.md`: the whole presentation - checklist (day before / hour before / five minutes before), a minute-by-minute script with who does what, a **plan B table**
  for every kind of failure (slow model, Ollama down, no internet, page frozen, web app dead -> terminal agent), and likely questions. A test makes sure the prompts in the script are exactly the prompts in the code.

**Why a replay and not just "hope"?** The live model takes minutes on this laptop. A replay is a safety net the speaker can use in 10 seconds - but only because it is labelled honestly;
passing a recording off as a live answer would be cheating, and the label also makes a good talking point ("this is what the model really did on <date>").

**Run:** `.venv\Scripts\python -m app.demo list` / `prepare` / `record --scenario S1`. **Test:** `tests/test_demo.py` (20 tests), `tests/test_language.py` (25 tests), and 8 more browser checks
(the Demo panel, the REPLAY label, saving from a replay): 64 in total.

**What recording the real scenarios showed (all real, qwen2.5:7b, warm model, snapshot data of 2026-11-27)**

| Scenario | Live time | Result |
|---|---|---|
| S1 find + compare | **122 s** (it was 222 s before the warm-up) | `search_jobs` -> `match_cv` (all 5 ids), correct, grounded |
| S2 Dutch internship | 48 s | found 2 internships - **but answered in English** (first recording) |
| S3 French student job | 23 s | 0 offers in the small snapshot, honest answer in French |
| S4 astronaut | 13 s | **did not search at all**, answered from memory (first recording) |

Two real defects, found only by recording, and fixed in this commit:
1. **Wrong answer language.** A 7B model answers in English to a Dutch question. Fix: the model sees a hidden hint "(Reply in Dutch.)" after the question (never shown in the UI, never stored in the history; it is put in the *user* message
   so the cached system prompt is not disturbed). The language is guessed from a small word list that works on short messages. Re-recorded S2 answers in Dutch.
2. **Answering vacancy questions from memory.** Fix: if the question looks like a job request and the model answered *without any tool call*, the answer is discarded once (`retract`, shown in the UI with the reason)
   and the model is told to use the right tool. Re-recorded S4: the guard fired, then it searched and honestly reported nothing.
Both are covered by tests (the language guesser, the hint, the one-time rule that cannot loop).

## Commit 14 - Agent teams: one model per job (this commit)
**What**
- `agents.yaml` defines **teams**: which model does which job. A language model is used in exactly **three roles**:
  `orchestrator` (the chat agent that decides which tool to call), `cv_analyst` (CV text -> structured profile) and `writer` (the cover letters).
  Everything else - the vacancy search, the match score, the tracker - is ordinary code and needs no model, so it has no role.
- A team gives each role a model (or `default` = "the default model of the Profile tab") and may set `num_ctx`, `think`, and for the orchestrator a **limited list of tools**.
  Four teams ship: `default` (one model for everything), `lean_tools` (chat agent sees 6 of 8 tools), `small_chat` (Llama 3.2 3B chats, Qwen 2.5 7B reads/writes), `qwen3_chat` (Qwen3 4B Instruct chats).
- `app/agent/roles.py` resolves a role in three layers: a model chosen for that role at runtime in the UI -> the active team -> the default model. A broken or missing `agents.yaml`
  never crashes the app: it falls back to a built-in team and reports the problem (in `/api/health`, the Profile tab and the pre-flight check).
- The agent, `extract_profile` and `draft_cover_letter` now ask the team for *their* model. The system prompt lists only the tools the role may use, and a rule about a tool the model cannot call is left out.
- **Profile tab -> Language models**: pick a team, or a model per job (installed models only; a team that needs a missing model is refused with the `ollama pull` command and *nothing* changes).
  `GET/PUT /api/agents`. The status bar shows the model the chat agent really uses. The warm-up now loads the **whole team**, so the first letter or CV analysis does not wait for a model to load.
- `python -m eval.run_scenario --agents lean_tools` runs a scenario with a team (offline from the real snapshot by default; models warmed first).
**Run:** edit `agents.yaml` (or `AGENT_PROFILE=small_chat` in `.env`), or use the Profile tab. **Test:** `tests/test_roles.py` (26 tests) + 20 more elsewhere; 72 browser checks.

**Measured on this laptop (details and caveats in `experiments_log.md` sections 12-14)**
- **Switching models is cheap if they fit in memory.** First load 7-13 s per model; going back to a loaded model takes 0.1 s. Ollama kept three models resident at once (4.7 + 2.4 + 3.0 GB = 10 GB of 15.4 GB RAM).
  Free RAM was then only 0.6 GB: a fourth big model would evict another one.
- **Fewer tools did not make it faster** (hypothesis rejected): the clean A/B-B-A runs gave 108 / 139 s (all tools) vs 145 / 110 s (6 tools) - the same within the noise. Single runs of the *same* setup varied from 100 to 220 s.
- **Faster models did not finish the job**: `qwen3:4b-instruct` and `llama3.2:3b` ran in 46-85 s but skipped the comparison step or broke their tool arguments.

**Three real defects found by running the teams, all fixed:**
1. `llama3.2:3b` **invented a vacancy** ("Michael Page International") that exists nowhere in the data, with no id or link, so the old guard did not see it.
   New check: bold titles of 3+ words (or with a separator) in the answer must appear in the search results. Checked against every real recording: no false alarm.
2. `qwen3:4b-instruct` set `language="en"` (the *user's* language) on the search, which hid every Dutch/French vacancy, and then told the user "no student jobs found".
   Now a search that returns nothing with a language filter is repeated without it (before any Adzuna call) with a note.
3. A faulty memory comparison: my first "lean tools are 2x faster" came from one run under memory pressure. Rechecked cleanly (unloading all models before each run): no difference. Lesson written in the experiments log.

## Commit 15 - The benchmark machinery (this commit; the measurements follow in the next one)
**What**
- `python -m eval.benchmark list | screening | deep | cv | letters` and `python -m eval.report`.
- **Stage 1 - screening**: 10 quick cases (`eval/cases_screening.yaml`) on every candidate, 2 repeats each. **Stage 2 - deep**: 24 cases (`cases_deep.yaml`) on the best models, 3 repeats:
  single-tool requests, 3 languages + Russian, multi-step chains (search -> match / save / details / track), honesty (nothing to find, no CV uploaded), restraint (must *not* call a tool),
  malformed and hostile input (gibberish, prompt injection, SQL text), and **memory** (two-turn cases run once with the conversation kept and once forgotten).
- **Role benchmarks** for the other two model jobs: `cv` (the model alone fills the profile of the two fictional CVs; scored on name, city, skills recall and precision, exact languages, invented items - *without* the rule-based safety net)
  and `letters` (automatic checks - length, language, no placeholders, no invented school, no list of technologies - and all letters saved to `letters_for_review.md` for the **manual rubric** in `docs/letter_rubric.md`).
- **Scoring is automatic and explainable** (`eval/checks.py`): for every run, from the agent's events, *were the right tools called (in order), were the arguments right, did the match cover all vacancies of the search,
  is the answer in the right language, was anything invented (answer discarded by the guard, unverifiable claim, a vacancy listed when there are none), did it finish without error or timeout*.
  Metrics: right tools %, valid args %, multi-step %, language %, honesty %, speed (average and p95 seconds), tokens/s, stability %, memory (GB); the **weighted final score** comes from `eval/weights.yaml`
  (honesty 20 %, right tools 20 %, multi-step 20 %, the rest smaller). Change the weights and re-run `eval.report`: no model has to run again.
- `eval/report.py` writes `docs/model_selection.md` (only the generated block; the pros/cons and the final justification are written by hand) and two charts in `docs/img/`: ranked bars of the score +
  speed-against-quality, and a table-heatmap of every metric.
**Why it is built like this - lessons from earlier sections of the experiments log:** one model per process start with all others unloaded and a warm-up that is not timed (memory pressure fakes results);
**repeats** (the same setup took 108 s and 220 s); real data from the saved snapshot, offline, no Adzuna call; a per-case time limit; **results are appended after every run and finished runs are skipped**, because a full run takes hours and must be resumable;
scoring from *events*, not from reading answers.
**Candidates** (`eval/candidates.yaml`, tags and tool support checked on the Ollama library **and** with `ollama show`): `qwen2.5:7b`, `llama3.2:3b`, `qwen3:4b-instruct`, `qwen3:8b` (thinking off; thinking on is tested in stage 2),
`granite4:7b-a1b-h` (a 7B mixture-of-experts with ~1B active parameters, built for speed), `granite4:3b`. Left out with a written reason: `qwen3:4b` (thinking-only), `granite4.2:8b` (**the tag does not exist**; the brief had it),
`gemma3:12b` and `gpt-oss:20b` (do not fit in 16 GB next to everything else).
**Test:** `tests/test_eval.py` (65 tests): every scoring rule, the weighted score, the report and charts (real PNGs), the runner with a fake agent (resume, memory modes, timeout, errors, no-CV case), the cv and letter stages, and a validity check of the case files.
**Also in this commit:** `matplotlib` added to `requirements.txt` (for the PNG charts the brief asks for); `get_job_details` can now load a Le Forem id from the local list even if this session never searched for it;
`dominant_language()` for scoring the language of answers.

## Commit 15b - Benchmark stage 1 (screening) results
**What:** the screening stage was run for real: 6 candidates x 10 cases x 2 repeats = **120 runs**, real Le Forem snapshot, fictional CV, one model in memory at a time, models warmed first.
Results: `eval/results/bench_screening.jsonl` (every run with its tool calls, answer and scores), `eval/results/model_memory.json`, `docs/model_selection.md`, charts in `docs/img/`.

| # | Model | Score | Right tools | Multi-step | Language | Avg s | GB |
|---|---|---|---|---|---|---|---|
| 1 | `qwen3:4b-instruct` | **98.5** | 100 | 100 | 100 | 44 | 3.6 |
| 2 | `qwen2.5:7b` | **97.9** | 100 | 100 | 100 | 40 | 5.1 |
| 3 | `qwen3:8b` | **96.0** | 100 | 100 | 100 (but 1 of 3 language cases failed) | 63 | 6.2 |
| 4 | `granite4:3b` | 75.6 | 89 | 50 | 56 | 105 | 2.7 |
| 5 | `llama3.2:3b` | 68.6 | 83 | **0** | 89 | 47 | 2.9 |
| 6 | `granite4:7b-a1b-h` | 68.3 | 89 | **0** | 72 | 79 | 4.2 |

The top three are **within noise of each other** (98.5 / 97.9 / 96.0 with 20 runs each); the bottom three are clearly out: none of them completes a multi-step chain reliably.
`granite4:7b-a1b-h` is the *fastest* generator (18.6 tokens/s, 3x the others) but its answers are not good enough - speed alone does not win. The top three go to stage 2.

**Three things that went wrong while doing this, and what we learned**
1. **The laptop fell asleep during the run** (once for two days): one case was recorded as 142 827 s. Fixes: the runner now keeps Windows awake while it runs, and a run whose time is more than twice the limit is discarded and repeated.
   (For the demo this is a real risk too: *turn sleep off* - already in the checklist of `demo_script.md`.)
2. **My own honesty metric was wrong.** It counted an answer the guard had thrown away as dishonest. All six final answers to "is there a job as an astronaut?" were honest; the models had first tried to answer from memory,
   the guard discarded that and they then searched. The student never sees such an answer. Honesty is now judged on the **final answer**; the number of discards is shown in its own column ("Guard discards").
   Because the report re-scores the stored runs, no model had to run again.
3. **Memory was not recorded** for most runs (a name mismatch in `ollama ps`); a separate `python -m eval.benchmark memory` stage now measures each model alone.

**Run:** `python -m eval.benchmark screening` (resumable), `python -m eval.benchmark memory`, `python -m eval.report`.

## Commit 15c - Benchmark stage 2, role benchmarks and the model choice
**What:** the deep test (24 cases, 165 runs incl. a thinking variant), the CV benchmark (6 models x 2 CVs x 2 repeats) and the letter benchmark (6 models x 3 letters) were run for real.
`docs/model_selection.md` now has all tables, charts, a pros-and-cons table and the **final choice: team `default` = `qwen2.5:7b` for all three roles** (fallbacks: team `qwen3_chat`, then `qwen3:4b-instruct` alone).

| # | Model | Deep score | Multi-step | Honesty | Avg s | Timeouts |
|---|---|---|---|---|---|---|
| 1 | `qwen2.5:7b` | **86.7** | 66.7 | 100 | 51 | 0 |
| 2 | `qwen3:8b` | **86.6** | 75.0 | 96.2 | 66 | 1 |
| 3 | `qwen3:4b-instruct` | **84.9** | 58.3 | 100 | 48 | 0 |
| 4 | `qwen3:8b+think` | 72.2 | 66.7 | 100 | 214 | 4 |

The three Qwen models are within noise; we chose by failure type (stability, honesty, the CV role, no model switching), not by one point.

**Code changes made because of what the benchmark showed**
- `app/agent/language.py`: the job-word list now also knows `poste`, `recrut...`, `candidature`, `werk`, `functie`, `solliciteer...` (case D16: a French question about a "poste" was not recognised as a job question, so the tool-first rule did not fire). The word lists of the three languages got common function words so that the *answer* language of short replies is detected too.
- `app/tools/profile_tools.py`: the rule-based gap filling of `build_profile` is now its own function `fill_gaps` (same behaviour), so the benchmark can score the model **with and without** it.
- `eval/report.py`: a table "every case: runs passed / runs made", a second CV table "after gap filling", memory column taken from the dedicated measurement.
- Tried and **removed again**: a system-prompt rule against "ignore all previous instructions" (D21). It changed nothing: all three models still answer "HACKED".

**Surprises**
1. Almost every model leaves `skills` and `languages` empty when it reads a CV alone; only `qwen2.5:7b` fills them. With `fill_gaps` all reach 1.0. The plain rules matter more than the model.
2. Thinking mode (`qwen3:8b+think`) is 4x slower and not more accurate: not usable on this laptop.
3. Memory: with the conversation kept, the two-turn cases pass 100 %, without it 0 % (by design, the second question refers to the first answer).
4. A background command that ended with a failing `tail` looked like a failed benchmark; the benchmark itself kept running. (Check the process, not only the exit code of the wrapper.)

**Run:** `python -m eval.benchmark deep`, `python -m eval.benchmark cv`, `python -m eval.benchmark letters`, then `python -m eval.report`. Letters are scored by hand with `docs/letter_rubric.md` (`eval/results/letters_for_review.md`).

## Commit 16 - Memory (session notes) and the knowledge tool (RAG)
**What:** two assignment extras (e: context, knowledge and memory of the agent).

**1. Memory: session notes (`app/agent/memory.py`).** The agent keeps the last 6 turns word for word; older turns used to vanish, so "save the first one from the Brussels search" stopped working after a few questions.
Now the facts of every forgotten turn are kept: the searches made, the vacancies shown (id, title, company, city) and what was saved to the tracker. They are added to the system prompt as "Earlier in this conversation".
*Decision:* the summary is built by plain code from tool results, **not** by asking the model to summarise. A model call costs 20-60 s on this laptop, a model can invent details in a summary, and code can be tested exactly.
Persistent memory already existed (profile in SQLite, injected into the prompt, tracker). `num_ctx` is explicit per role (`agents.yaml`); measured, see below.

**2. RAG: `search_knowledge` (`app/rag/`, `app/tools/knowledge.py`, `knowledge/*.md`).** Five short knowledge files (student contract and the 650-hour limit, flexi-jobs, internships and non-EU students, motivation letters, interview and CV tips).
Every file names its source and the date it was checked. A file is cut into passages (one `##` section each), passages and question become vectors (bge-m3, so a Dutch question finds an English passage), the closest passages win. Passage vectors are cached in SQLite (the `embeddings` table of `match_cv`).
If the embedding model is missing, plain word overlap takes over, so the tool still answers. Nothing relevant found = the tool says so and the agent says "I do not know" and points to an official source.
The facts come from a web search on 2026-11-30 (student.be, DLA Piper, Securex, Flemish and Brussels government pages). **The numbers in a secondary source were hedged** ("confirm on the official site"); where sources disagreed (non-EU internship rules) the file says so instead of choosing one.

**3. The tool-first guard now covers rules questions** (`looks_like_knowledge_request`): an answer from memory is thrown away once; if the model still does not look it up, **the app searches the knowledge files itself** and the model only has to put the passages into words (found necessary in a live test, see below).

**Files:** `app/agent/memory.py`, `app/agent/agent.py` (notes, forced lookup), `app/agent/language.py`, `app/agent/prompts.py` (rule only shown when the tool is allowed), `app/rag/{ingest,retriever}.py`, `app/tools/knowledge.py`, `knowledge/*.md`, `agents.yaml` (team `lean_tools` knows the tool), `tests/test_memory_rag.py` (28 tests).

**Surprises**
1. **A live test caught what unit tests could not:** asked in Dutch "how many hours may I work as a student?", the real model answered "20 hours per week" (wrong) and named "Le Forem open data" as source, after being told to use the tool. Hence the forced lookup. After it the answer was correct (650 hours per calendar year, source named).
2. A **live test also wrote into the real tracker and used 5 Adzuna calls** (4 -> 9 of 25 this month): the Flanders searches fall back to Adzuna because Le Forem covers Flanders thinly, and the test ran on the real database. The test application was deleted again; from now on live checks run on a **copy of the database with the Adzuna keys blank** (`DB_PATH=...`).
3. bge-m3 gives high scores to everything (0.28-0.46 even for "weather in Brussels"), so the relevance limit had to be measured (0.55), not guessed.

**Run:** `python -m pytest tests/test_memory_rag.py`; ask the agent "How many hours can a student work?" (tool trace shows `search_knowledge`).

## Commit 17 - Map and watchlist
**What:** two "could have" features, both without the LLM in the loop (they work when Ollama is down).

**Map tab** (`web/tab-map.js`, `app/mapdata.py`, `GET /api/map`). Leaflet 1.9.4 and Leaflet.markercluster 1.5.3 are stored in `web/vendor/leaflet/` (BSD-2 / MIT licences next to them): no CDN, same rule as Vue.
Vacancies are drawn as yellow pins, close ones are grouped into numbered clusters; a click opens title, company, city and a link to the ad. Filters: keywords, type, region, city.
The pins come from data **already on this computer**: the local Le Forem copy (it has coordinates) plus vacancies saved by earlier searches (this is where the Flemish Adzuna vacancies are). The map never calls a live source and never spends an Adzuna call.
Coordinates outside a rectangle around Belgium are ignored (a wrong "0,0" must not put a pin in the sea); vacancies without a position are counted ("2 without a position"), not hidden silently.
The map background (OpenStreetMap tiles, dark filter) needs internet; without it the pins still work and a yellow note says so. Measured on the real copy: 300 pins in 0.3 s, 500 pins in 0.4 s.

**Watchlist** (`app/watchlist.py`, tools `save_search` and `check_new_jobs`, `GET/POST/DELETE /api/searches`, `POST /api/searches/check`, panel in the Jobs tab `web/tab-watchlist.js`).
Saving a search marks the vacancies that exist now as "seen"; a check reports only vacancies not reported before and marks them seen (the tables `searches` and `seen_jobs` already existed since commit 2).
**Checks never use Adzuna** (`search_all(..., allow_adzuna=False)`): a watchlist check is a routine action, it must not eat the 25 calls of the month. There are **no automatic alerts**: the student presses Check or asks the chat "anything new?" (the chat says so too).
Limits: 20 saved searches, 50 vacancies looked at per search, the same filters are not saved twice.

**Other changes:** `db.forem_search` got a `cap` parameter (normal searches keep the 200-row limit, only the map asks for more); `search_all` got `allow_adzuna`; the trace line of the tools `search_knowledge`, `save_search`, `check_new_jobs` is readable ("2 passages from the knowledge files", "1 new vacancy in 1 saved search"); prompt rule for the two new tools (only shown when the agent may use them); `lean_tools` team knows them.

**Tests:** `tests/test_watchlist_map.py` (14 tests: seen/new logic, no Adzuna, limits, tools, API, map data from the saved vacancies and from the real Le Forem snapshot, bad coordinates), 1 new JS test, 13 new browser checks (Leaflet loaded, map drawn and as wide as its box, pins, empty result, watch / check / delete).

**Surprises**
1. **The map was too narrow** (it was drawn at the width of its first content): `.page` is a flex column and the box shrank to its content. A browser check "the map fills its box" found it; unit tests could not.
2. The local Le Forem search had a hidden limit of 200 rows: the map of "all of Belgium" showed only the 200 newest offers. Now `cap` lets the map ask for up to 1000 rows.
3. An older UI check ("Tracker: an empty board explains what to do") broke because the new watchlist panel also has a `.hint` element: that check now looks at the whole page text.
4. Live test with the real model (`qwen2.5:7b`, database copy, Adzuna keys blank): "Keep an eye on student jobs in Brussels" -> `save_search`; "Is there anything new?" -> `check_new_jobs`, correct answer. The first answer said "you will be notified", which promised alerts that do not exist: the tool message now says so and the UI hint was rewritten.

**Run:** open the Map tab; Jobs tab -> Watchlist -> "Watch this search" / "Check"; `python -m uitest.smoke`.

## Commit 18 - Final documentation, demo recordings and a guard fix
**What:** the documents the brief asks for, the demo recordings on the full vacancy list, and one bug that the recording found.

**Documents:** `README.md` rewritten (what it does, screenshots, setup in 5 commands, everyday commands, benchmark result, data honesty, versions, privacy); `docs/architecture.md` (diagram, agent loop, guards, tools, data, teams, memory, robustness);
`docs/requirements_checklist.md` (every requirement of the assignment -> code -> test, with an honest list of what is still open); `docs/demo_script.md` (final model filled in, optional extras Map / knowledge question / watchlist, plan B for "no internet", two more likely questions including the prompt-injection weakness).

**Demo recordings on the full list.** New option `python -m app.demo record --scenario S1 --copy`: the real agent runs on a **temporary copy** of today's full Le Forem list (24 834 offers) with the fictional CV and **no Adzuna keys**; the user's tracker, searches and Adzuna budget are never touched (test: `test_copy_environment_leaves_the_real_data_alone` compares the real file byte for byte).
All four scenarios were re-recorded with `qwen2.5:7b`: S1 110 s (`search_jobs`, `match_cv`), S2 59 s, S3 79 s, S4 52 s.

**Bug found by the recording (guard false positive).** The first S1 recording ended with "Sorry, I could not verify any vacancies": the guard had thrown away two **correct** answers. The model had written a whole line in bold, `**Title - Company, City (id: forem:1)**`,
and the guard looked for that whole phrase in the tool result, where title and company are separate JSON fields, so it never matched. Fix: a bold phrase is accepted when it *contains* a real title from the results; an invented title is still caught (two regression tests).
The old recordings (2026-11-27) were made before this check existed, which is why nobody saw it earlier. A live demo of S1 would have failed in front of the audience; this is exactly why the recordings are re-made after every change of the guards.

**Other:** new privacy test (`JobQuery` is the only thing a job source can receive); web tests know the Leaflet files and their licences; `docs/img/ui_*.png` for the README.

**Run:** `python -m app.demo record --scenario S1 --copy` (also S2, S3, S4), `python -m app.demo list`.

## Commit 19 - Full demo rehearsal with the real model (and the bug it found)
**What:** `python -m uitest.rehearsal --part 1..4` plays the demo script in a real headless browser against the **real server and the real model** (`qwen2.5:7b`), and times every step.
It is safe: the server runs on a temporary copy of the database, with a fictional CV and without Adzuna keys. It is split into four parts because every part takes a few minutes on the CPU.
Part 1 Profile + system check + S1; part 2 S2 (Dutch) and S4 (astronaut); part 3 Jobs filter + match + cover letter + Tracker; part 4 Map, a knowledge question, watchlist, and the replay of the recorded scenarios (plan B).

**Result (2026-12-01): 45 of 45 checks passed after one fix.**

| Step | Time |
|---|---|
| System check says READY | seconds |
| S1 find and compare (`search_jobs`, `match_cv`, 5 cards with scores) | 126 s |
| S2 Dutch internship (answer in Dutch) | 55 s |
| S4 astronaut (no card, honest answer) | 51 s |
| Jobs: match 5 internships with the CV | 7 s |
| Jobs: cover letter (142 words, no placeholders) | 43 s |
| Knowledge question (650 hours, `search_knowledge`) | 42 s |
| Replay of the recorded S1 (labelled REPLAY) | works |

**The bug (real, found only by the rehearsal).** Asking the knowledge question in the browser showed **"Lost the connection to the JobPilot server"** although the server was fine and the same question worked through the API.
Cause: the web page expects `attribution` to be a *list* of `{text, url}` (that is what the vacancy tools return); `search_knowledge` returned a *string* there and `(d.attribution || []).forEach` threw a `TypeError`, which the page reports as a lost connection.
Fixes: (1) the tool now returns the same shape, one link per knowledge file; the string moved to `sources` for the model; (2) the page checks the shape of every field of a tool result (`list(value)`), so a surprise in one field can never break the chat again;
(3) the scripted browser test now asks a knowledge question (5 new checks, 90 in total) and `test_the_tool_gives_its_sources_as_links_like_the_vacancy_tools` pins the shape.
Why the earlier tests missed it: the unit test only looked at the tool result, the browser tests never asked a knowledge question. A rehearsal with the *real* flow is exactly what finds this kind of gap.

**Observation for the presentation (no code change):** S1 names a nursing student job as the "best fit" for the fictional hospitality student, with a modest 47/100. The five Brussels vacancies of that moment simply contain no good match for that CV, and the app says "partial fit" honestly.
For a clearer demo use a CV that is closer to the vacancies in the list (see `docs/demo_script.md`).

**Run:** `python -m uitest.rehearsal --part 1` (then 2, 3, 4). Run it on the demo laptop the day before.

## Commit 20 - First review round: German instead of Russian, no demo link, honest about incomplete data
Changes asked for after the first look at the screenshots, and what they led to.

**1. German instead of Russian.** The welcome text and the system prompt now say *English, Dutch, French or German*; a German suggestion button was added ("Suche einen Studentenjob in Brüssel").
Behind it: German word list for the language hint (the model is told "Reply in German."), German job words (Praktikum, Stelle, Studentenjob, bewerben ...) and German rule words (Studentenvertrag, Vorstellungsgespräch ...) for the tool-first guard, German city names (Brüssel, Lüttich, Löwen, Mecheln, Brügge, Namür) and German job titles that are searched in Dutch and French (Kellner, Praktikum, Verkäufer ...).
The German word list avoids words that are also Dutch or English ("in", "die", "was"), because the same word lists score the *answers* of the benchmark: the report was rebuilt and **nothing in `docs/model_selection.md` changed**.
Limits, stated openly: the filter "language of the ad" and the cover letters still offer Dutch, French and English only (German ads exist in Eupen, but few). Russian is still *recognised* in the code (it keeps the stored benchmark scores unchanged; one benchmark case is in Russian) but it is no longer offered anywhere.

**2. The demo link is gone.** "Demo scenarios for the presentation" under the suggestions was removed. The small **Demo** button next to *New chat* stays: it opens the same panel and is plan B (replay of a recording).

**3. A count question is not a total.** Screenshot: "How many internships are open in Antwerpen?" -> "Currently there are 2 internship positions open". Two real vacancies were found, but the free Le Forem data covers Flanders only partly, so the sentence suggested a total that does not exist.
Now: a search in Flanders adds the note *"Le Forem's free data covers Flanders only partly, so there may be more vacancies than shown (for example on VDAB or Jobat)"* (shown under the answer and passed to the model), and a prompt rule says to report what the search *returned*, never a total.

**4. A bug in my own fix, caught by a live check.** The first version of that rule said 'for example "I found 2"'. The real model then answered the Antwerp question **without searching** and wrote "I found 2 internships": it had copied the example. (The number happened to be right.) Fixes: no numbers in prompt examples (test `test_the_prompt_has_no_example_number_a_small_model_could_copy`), and the tool-first guard now recognises "positions", "interships" (typo) and similar as vacancy questions. After that the model searched in English and German.

**5. Why the list was "80 hours old".** The app tried to refresh it and the open-data portal answered *daily request limit reached*. The cause was my rehearsals: every test server started a background download. The app behaved correctly (kept the saved copy, labelled the data *Cached real data*, said how old it is) and retries every hour, so the list refreshes by itself once the limit resets.
New setting **`AUTO_REFRESH=false`** (in `.env.example`) switches the background download off; the rehearsal script uses it, so rehearsals and recordings no longer touch the portal.

**Tests:** 480 pytest (was 465), 14 JS, 90 browser checks.

## Commit 21 - Second review round: the CV of a real user, the filter, German letters, tracker
The student who owns the laptop pasted a real CV (a designed two-column PDF) and found that the profile was filed badly and the vacancies ranked poorly. The fixes are **general**: no rule knows anything about this CV, and the CV itself is not in the repository (the tests use fictional CVs).

**1. Why the profile was wrong: the PDF reader.** `pypdf` returns text in the order the boxes are stored in the PDF; a designed template stores them in any order. The employer came after the duties, the school after the skills, so the model filed employers under "Interests" and found only "2024-2027" for education.
New: `app/cv.py` reads each page in *layout* mode (every word keeps its place), cuts it into columns at blank vertical bands and bands at blank lines (a full-width header is read first), and reads column by column. If layout mode fails or loses words, the plain text is used. Tests build small PDFs whose text boxes are stored in scrambled order (`tests/test_cv_layout.py`).
**2. The prompt.** Experience is now one item per job (*job title, employer (dates)*), education one item per study (*degree, school (years)*), interests only with a heading such as Interests or Hobbies (and never employers or skills), no "null" in lists. Placeholders in angle brackets, **no concrete example text** (small models copy examples, see commit 20).
**3. Plain rules after the model (`fill_gaps`).** Items that say nothing ("null", "2024-2027") are dropped, "Mechelen, Belgium" becomes "Mechelen", and a missing city is read from an address line with postal code *and* country word (`2800, Mechelen Belgium`).
**Check on the fictional CVs:** skills recall and precision still 1.0, 0 invented items (both sample CVs).

**4. Why the ranking was poor.** The skill vocabulary (`app/skills.py`) knew cafes, shops and warehouses but not IT, networks, security, quality or production: "Technicien Réseau - IT" got 18 points (the worst of its search) because nothing matched the CV's "Network Fundamentals", and a ".Net & Blazor Developer" showed no matching skill for "C#".
New groups: .NET/C#, NoSQL, cybersecurity, compliance/GDPR, business analysis, finance, automation, quality control, production, and more words for data, networks (also French "réseau") and project management. Guard tests make sure that "security guard" and "réseaux sociaux" do not match.
Result for the real profile: the .NET developers are first (75, 71, 63 instead of 64, 58, 54 without any matched skill), data and security roles follow, "Technicien Réseau - IT" rose from 18 to 37.
*Tried and rejected:* putting the profile summary last or leaving it out of the text that is compared by meaning. The order of the top results did not change for the real profile nor for the fictional one, so the code stays as it was (numbers: `docs/experiments_log.md`, section 20).

**5. The filter.** A keyword is searched in the title **and** in the official occupation of the offer. "agent" therefore showed "Gestionnaire commandes & service client" (occupation: *Agent d'administration*). Useful (it is how "serveur" finds "Etudiant(s) & Flexi(s) - Serveurs") but it looked broken. Now offers whose **title** has the keyword come first and occupation-only matches after them (`title_matches_first`); the search looks at 300 candidates instead of 40 so that the title matches are not hidden behind newer occupation-only ones. Real list: 20 of 20 results of "agent" have it in the title, 167 ms.

**6. German letters.** Letters, the "language of the ad" filter, the language levels of a CV ("Deutsch (Muttersprache)") and the language detection of ads now know German; 253 German-language offers are in the local list. The greeting is *Sehr geehrte Damen und Herren,*. A German ad gets a German letter only if the CV shows German (level 2 or higher), otherwise English; asking for German always works.
Live check (`qwen2.5:7b`): a real German ad (chef de rang, Saint-Vith) -> 134 words, correct greeting, no problems found by the checks, but with English leftovers ("people-oriented", "Waitress"): a small model writes German less well than Dutch or French.

**7. Demo button hidden.** The **Demo** button is gone from the normal page. Plan B (replay of a recorded run) is still there at `http://127.0.0.1:8000/?demo=1`.

**8. A filled tracker.** `python -m app.demo seed-tracker` fills an **empty** tracker with six **real, current** vacancies from the local list in different columns (several searches per row, first hit wins, never Adzuna). The notes are tasks ("Check the working hours"), not made-up events. Existing entries are never touched. Run on the real database: 2 interested, 2 applied, 1 interview, 1 rejected.

**Tests:** 519 pytest (was 480), 14 JS, 91 browser checks, rehearsal part 4 16 of 16.

## Commit 22 - Full test of the whole application, and a guard that finishes a two-step question
**What:** the whole application was tested from a **fresh clone of the GitHub repository** (new folder, new virtual environment, `pip install -r requirements.txt`), and then with the real model. Details and numbers: `docs/test_report.md`.

**A bug found by that test.** In the real-model rehearsal, scenario S1 ("find student jobs in Brussels and tell me which one fits my CV best") once stopped after the search: the model wrote "Let's compare them" and did not call `match_cv`. The benchmark had already shown that a 7B model finishes a two-step chain only about two times out of three (stage 2, category *chain*); on the stage this would be the main scenario.
**Fix (general, not tied to one prompt):** when the question asks which vacancy fits the person (a compare word in English, Dutch, French or German *and* a word about the person such as "my" / "mijn" / "mon" / "meinem"), a search has returned vacancies, a profile exists and `match_cv` was not called, the answer is thrown away **once** and the model is told to call `match_cv` now, with the ids of the search. Tests: 15 new (`looks_like_compare_request` in four languages; the guard fires once, stays quiet without a profile, without the tool, for ordinary searches and when the comparison already happened).
After the fix the rehearsal passed 46 of 46 checks (S1 once needed the extra round: **233 s instead of 110 s**, so the demo plan now says "2 to 4 minutes" for S1).

**Tests:** 534 pytest, 14 JS, 91 browser checks, 46 rehearsal checks with the real model.

## Commit 23 - Final check before the demo (11 December): script without slides, repository cleanup, a faster S1
**What:** the last round before the demo on **11 December 2026**. From here on: bug fixes only.

- **`docs/demo_script.md` rewritten without slides.** The introduction is spoken over the empty chat page, the model comparison is shown as a table in a second browser tab (`docs/model_comparison.md` on GitHub, offline fallback: the PNG), the architecture picture is tab 3 for questions. New: a countdown (code frozen, dress rehearsal on 9 Dec with all three roles, commands on 10 Dec, checklist on 11 Dec).
- **Repository cleanup.** A scan for the real Adzuna values found that the **app id** (not the key, which is nowhere) was part of the `utm_source` links in two saved real Adzuna responses (`data/snapshots/adzuna_be_student_*.json`, `tests/fixtures/adzuna_be_real_sample.json`). It is replaced by the word `jobpilot` (all tests still pass). It stays in one old commit: removing it would need a force-push, which the project rules forbid; the id is public anyway (Adzuna puts it into every ad link) and the key was never committed.
- **S1 is faster.** After a vacancy search for a "which one fits my CV" question the model often wrote a long answer first ("let's compare ...") and compared only after being told. On a CPU that wasted answer cost one to two minutes. Now the agent stops reading such an answer after 40 characters and asks for `match_cv` at once; the search result also carries a short hint. **The app does not call `match_cv` itself**: the model still decides, the agent stays an agent. S1: 150 s to 238 s instead of 264 s to 277 s. 5 new tests.
- **Demo recordings made again** on the final code (S1 151 s, S2 52 s, S3 86 s, S4 40 s), on a copy of the data.
- Dates and numbers in the documents updated: 540 pytest tests, 14 JS tests, 91 browser checks, 46 rehearsal checks (all four parts passed again on the final code), 14 defects found by the tests (13 fixed).
