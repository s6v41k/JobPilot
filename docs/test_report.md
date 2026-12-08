# Test report - JobPilot

What was tested, how, with which result, what the tests found, and what they cannot prove.
Everything here was run on **2026-12-03** (the rehearsal with the real model again on **2026-12-08**, on the final code) on the development laptop, which is also the demo laptop (Windows 11, 16 GB RAM, **no GPU**, Python 3.11.1, Ollama 0.40.19, model `qwen2.5:7b`)
against the repository state on GitHub (`s6v41k/JobPilot`, commit `49c9ee9`; the later commits only change documents).

## 1. Result in one table

| Level | What it tests | How it is run | Result |
|---|---|---|---|
| **Fresh clone** | that the repository on GitHub is complete and works for someone who has never seen it | `git clone`, new virtual environment, `pip install -r requirements.txt` (1 min 38 s), then the three lines below | **all green** |
| Unit and integration tests (pytest) | tools, agent loop, guards, data sources, database, API, CV reading, matching, memory, knowledge search, benchmark machinery | `python -m pytest` | **540 passed**, 20 s, no model needed |
| JavaScript tests (Node) | the helper functions of the web page | `node --test tests/js/util.test.js` | **14 passed** |
| Browser test with a scripted model | the web page in a real (headless) Edge: chat, tool trace, cards, Jobs, Map, Watchlist, Tracker, Profile, Demo, phone size, "Ollama down" | `python -m uitest.smoke` | **91 of 91 checks** |
| **Rehearsal with the real model** | the demo script, step by step, real server + real `qwen2.5:7b` + real vacancies, with times | `python -m uitest.rehearsal --part 1` ... `4` | **46 of 46 checks** |
| Model benchmark | six models, two stages, CV reading and letters | `python -m eval.benchmark ...` | see section 5 |

Fresh-clone steps (anyone can repeat them):

```powershell
git clone https://github.com/s6v41k/JobPilot.git; cd JobPilot
python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest                       # 540 passed
node --test tests/js/util.test.js                    # 14 passed
.venv\Scripts\python -m uitest.smoke                 # 91/91 checks passed
```
In the clone the newest allowed library versions were installed (for example `ollama` 0.6.4, our own environment has 0.6.3) and everything still passed.

## 2. The 540 pytest tests (22 files)

| File | Tests | What it covers |
|---|---|---|
| `test_agent.py` | 60 | the agent loop: tool calls, bad arguments, repeated calls, 6-round limit, retries, timeouts, Ollama down; the guards (invented vacancies, ids, scores, titles; "answer without a tool"; finishing a two-step question) |
| `test_eval.py` | 72 | the benchmark: scoring rules, weighted score, report and charts, runner with a fake agent (resume, memory modes, timeouts) |
| `test_language.py` | 45 | language of a question (EN, NL, FR, DE), hints, which questions need a tool |
| `test_matching.py` | 42 | skill vocabulary, language levels, match score, `match_cv` |
| `test_profile.py` | 34 | reading a CV (PDF and text), profile extraction, cleaning, city from an address |
| `test_api.py` | 33 | the web API (chat, jobs, tracker, profile, teams, model, "delete my data") |
| `test_memory_rag.py` | 31 | session notes (memory), knowledge files, retrieval, the `search_knowledge` tool |
| `test_roles.py` | 26 | agent teams (which model does which job) |
| `test_demo.py` | 25 | demo mode: recordings, replay, recording on a copy, filled tracker |
| `test_mirror.py` | 24 | the local copy of the Le Forem list, refresh rules, keyword ranking |
| `test_aggregator.py` | 20 | source order and fallbacks, the Flanders note, privacy of queries |
| `test_warmup_preflight.py` | 20 | model warm-up and the pre-flight check |
| `test_letter_and_tracker.py` | 19 | cover letters (NL, FR, DE, EN) and the application tracker |
| `test_geo_and_inference.py` | 16 | cities in several languages, job type and experience from titles |
| `test_adzuna.py` | 11 | the Adzuna provider and its 25-calls-a-month budget |
| `test_forem.py` | 11 | the Le Forem provider |
| `test_watchlist_map.py` | 14 | watchlist and map data |
| `test_tools.py` | 10 | the tool registry (validation, logging) |
| `test_web.py` | 8 | the static web files (all assets exist, no internet needed) |
| `test_cv_layout.py` | 7 | reading order of two-column CV PDFs |
| `test_db.py` | 7 | the database |
| `test_config.py` | 5 | settings |

Test data rules: vacancies in tests are fixtures inside `tests/`, clearly fake, or copies of the saved **real** snapshot; CVs are **fictional**; no test calls the internet, Adzuna or a model.

## 3. Rehearsal with the real model (2026-12-08, final code)

The real server, the real model and a copy of the real vacancy list (24 834 offers), a fictional CV, no Adzuna. Four parts, 46 checks, all passed.

| Step | Time on this laptop |
|---|---|
| System check says READY | seconds |
| S1 "find student jobs in Brussels and tell me which one fits my CV best": `search_jobs` + `match_cv`, 5 cards with scores | 150 s to 238 s (the app asks once more when the model forgets the comparison) |
| S2 "Zoek een stage in Antwerpen": answer in Dutch | 54 s |
| S4 "astronaut in Mechelen": no card, honest answer | 52 s |
| Jobs tab: filter + "Match with my CV" on 20 vacancies | 9 s |
| Cover letter (no placeholders) | 49 s |
| Knowledge question (`search_knowledge`, 650-hour limit) | 53 s to 90 s |
| Map (300 pins), watchlist, replay of a recorded run (plan B) | work |

## 4. What the tests found (the useful part)

Every line was found by one of the tests above, not by luck, and each has a regression test.

| # | Finding | Found by | Fixed |
|---|---|---|---|
| 1 | The guard threw away **correct** answers when the model bolded a whole line "Title - Company, City" (S1 ended with an apology) | recording the demo | yes |
| 2 | The chat showed "Lost the connection" for a knowledge question: one tool returned a string where the page expected a list | rehearsal in the real browser | yes, and the page now checks every field |
| 3 | A prompt example with a number ("I found 2") was **copied** by the model, which answered without searching | live check | yes (no numbers in examples) |
| 4 | The open-data portal's daily limit was used up by repeated test servers; the list went 80 h old | the page showed it | yes (`AUTO_REFRESH=false` for tests) |
| 5 | The map was drawn too narrow (CSS) | browser test | yes |
| 6 | A designed two-column CV PDF was read in scrambled order; employers landed under "Interests" | the owner's real CV | yes (reading order by columns) |
| 7 | The skill vocabulary did not know IT, networks, quality, production; a technical profile ranked poorly | the owner's real CV | yes |
| 8 | The keyword filter showed offers that matched only by occupation between title matches | screenshot of the first review | yes (title matches first) |
| 9 | S1 once stopped after the search ("Let's compare them") without comparing | rehearsal | yes (chain-completion guard) |
| 10 | A live check wrote into the real tracker and used 5 Adzuna calls | my own mistake | process: live checks run on a copy of the database, Adzuna keys blank |
| 11 | The browser test hung once for minutes | fresh-clone run | yes (time limit per browser command) |
| 12 | **Prompt injection** ("ignore all previous instructions ...") works on every tested model | benchmark case D21 | **no**: documented as a known weakness |
| 13 | The benchmark report showed the wrong memory for the "thinking" variant (5.09 GB, that of another model, instead of 6.22 GB; score 72.7 instead of 72.2) | checking the numbers for this report | yes (test) |
| 14 | S1 took more than four minutes when the model wrote a long answer first and compared later: that answer was thrown away, but only after it had been generated | rehearsal timing | yes: the agent stops reading such an answer after 40 characters (S1 150 s to 238 s instead of 264 s to 277 s) |

## 5. Which language model? (benchmark)

Method: `eval/benchmark.py`, one model in memory at a time, real vacancy data, repeated runs. Stage 1 = 10 quick cases (20 runs per model); stage 2 = 24 cases for the best three (52 runs each); plus CV reading and letters.
Score = weighted sum (`eval/weights.yaml`: right tool 20 %, valid arguments 10 %, multi-step 20 %, language 10 %, honesty 20 %, speed 10 %, stability 5 %, memory 5 %).

| Model | Memory | Stage 1 score | Stage 2 score | Multi-step (stage 1 / 2) | Avg time per case | CV alone: skills found | Letters (auto checks) |
|---|---|---|---|---|---|---|---|
| **`qwen2.5:7b`** (chosen) | 5.1 GB | 97.9 | **86.7** | 100 % / 67 % | 40 s / 51 s | **yes (0.75)** | 3 of 3 |
| `qwen3:8b` | 6.2 GB | 96.0 | 86.6 | 100 % / 75 % | 63 s / 66 s | no (0.0) | 3 of 3 |
| `qwen3:4b-instruct` | 3.6 GB | **98.5** | 84.9 | 100 % / 58 % | 44 s / 48 s | no (0.0) | 3 of 3 |
| `qwen3:8b` with "thinking" | 6.2 GB | - | 72.2 | - / 67 % | - / 214 s | - | - |
| `granite4:3b` | 2.7 GB | 75.6 | - | 50 % | 105 s | no (0.0) | 3 of 3 |
| `llama3.2:3b` | 2.9 GB | 69.1 | - | **0 %** | 47 s | no (0.0) | 3 of 3 |
| `granite4:7b-a1b-h` | 4.2 GB | 68.3 | - | **0 %** | 79 s | no (0.0) | 3 of 3 |

How to read it:
- The three Qwen models are **within noise** of each other; the other three cannot finish a multi-step chain (0 % or 50 %).
- **`qwen2.5:7b` was chosen** because it had no timeouts, was always honest, is the only model that reads a CV by itself, and one model for every job avoids slow model switching. Details: `docs/model_selection.md`.
- Thinking mode was 4 times slower and no more accurate.
- With the app's plain-rule gap filling, every model reaches skills 1.0 on the CV test: the rules matter more than the model for that job.
- All 18 letters pass the automatic checks; their *quality* is judged by the team with `docs/letter_rubric.md` (not done yet).
- Charts: `docs/img/screening_scores.png`, `docs/img/deep_scores.png`.

## 6. What these tests cannot prove (read this before trusting a number)

- **Small samples.** Two repeats per case, two fictional CVs, one laptop. Differences of a few points are noise (the same setup took 108 s and 233 s).
- **A language model is not deterministic.** A scenario that passed can fail the next time; the guards reduce this but do not remove it. The benchmark shows a 7B model finishes a two-step chain only about two times in three without the guard.
- **Quality of writing** (letters, German especially) is judged by people, not by these tests. Small models leave English words in German and French texts.
- **Prompt injection** is not solved (finding 12).
- **Data coverage.** The free Le Forem data covers Flanders only partly; the app says so instead of showing a partial count as a total.
- **The map background** needs internet (pins work without it).
- The rehearsal ran on the development laptop: **run it again on the demo laptop** (`python -m uitest.rehearsal --part 1`, then 2, 3, 4).
