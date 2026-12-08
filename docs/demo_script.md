# Demo script - 11 December 2026 (15-minute slot, about 11 minutes of live demo, no slides)

**Golden rule: the demo must not crash. Stability beats features.** Every step below has a plan B, and plan B is
always *honest* - we never pretend a recording is a live answer.

We show the application itself, not slides: the introduction is spoken over the empty chat page, and the model comparison is shown as a table in a second browser tab.

Roles: **Driver** (keyboard), **Speaker** (talks, watches the clock), **Backup** (reads the screen for trouble, runs plan B commands).

---

## 1. Before the demo

### Countdown
| Date | What |
|---|---|
| until 10 Dec | **code is frozen**: only fixes of real bugs, each with a test; no new features |
| 9 Dec | full dress rehearsal by the team, **all three roles**, with a clock; swap roles once |
| 10 Dec (the day before) | the commands below, then **no more changes** |
| 11 Dec | "one hour before" list, then the demo |

### The day before (10 Dec)
```powershell
.venv\Scripts\python -m app.demo prepare                 # fresh vacancies + fresh real snapshot + warm-up + pre-flight
.venv\Scripts\python -m app.demo list                    # every scenario should say "recorded" (re-record: see below)
.venv\Scripts\python -m app.preflight --chat             # must end with READY
.venv\Scripts\python -m pytest                           # no failures
.venv\Scripts\python -m uitest.smoke                     # all checks passed
.venv\Scripts\python -m uitest.rehearsal --part 1       # the whole script with the REAL model, times every step (then --part 2, 3, 4; safe: works on a copy)
```
- Upload the demo CV in **Profile**, press *Analyze my CV*, correct the profile (city, education), and leave it saved. A CV that is close to the vacancies on screen (student jobs, IT, customer service) gives a clearer "best fit" than a fictional hospitality student.
- The **Tracker** must not be empty: if it is, `.venv\Scripts\python -m app.demo seed-tracker` puts six real, current vacancies into it.
- If the code changed after the last recording, record again (about 8 minutes, on a copy of the data, your tracker stays untouched): `.venv\Scripts\python -m app.demo record --scenario S1 --copy` (also S2, S3, S4). Commit `data/demo_recordings/` and `data/snapshots/` so nobody loses them.
- The open-data portal has a daily request limit: do **not** run the rehearsal or `prepare` many times on the same day.

### One hour before (11 Dec)
- Laptop **plugged in**, power mode "best performance", sleep and notifications **off**. Close every other program (RAM is shared with the model).
- Start Ollama (tray icon), then `.venv\Scripts\python -m app.main` and open http://127.0.0.1:8000 in the browser.
- Wait until the status bar shows the model name **without** "loading...". Open **Profile -> System check -> Quick check**: it must say READY.
- Run scenario S1 once as a rehearsal (it also warms everything), then press **New chat**.
- Prepare the browser tabs: **1** the app; **2** the model table: https://github.com/s6v41k/JobPilot/blob/main/docs/model_comparison.md (offline fallback: open the file `docs\img\model_comparison_table_light.png`); **3** the architecture picture: https://github.com/s6v41k/JobPilot/blob/main/docs/architecture.md (only if someone asks how it works inside).
- Open a second terminal in the project folder (plan B), and keep this file open on another screen.

### Five minutes before
`New chat`, browser zoom 110-125 % so the back row can read, go to tab 1, **Chat** page (the Demo panel is hidden: it only opens at `/?demo=1`).

---

## 2. The script

| Time | Screen | Driver does | Speaker says |
|---|---|---|---|
| 0:00 - 1:00 | Chat (empty page) | nothing, stay on the welcome page | The problem: a student in Belgium searches jobs on many sites in several languages, and nobody tells them which job fits *them*. JobPilot is a local AI agent: it runs on this laptop, reads the CV, searches **real** vacancies and decides by itself which tools to use. The CV never leaves the laptop. |
| 1:00 - 1:45 | Profile | open **Profile**, scroll to the profile form, then **System check -> Quick check** | The agent works from this profile, which the student can correct. The check shows that Ollama, the models and the data are ready. |
| 1:45 - 5:15 | Chat | type the S1 prompt (the Demo button is hidden on purpose, see plan B) | *"Find student jobs in Brussels and tell me which one fits my CV best."* Nobody told it to compare with the CV - watch the chips: it **searches**, then **matches** all the vacancies by itself. (While the model works: "a 7-billion-parameter model on a laptop CPU, no cloud".) |
| 5:15 - 6:15 | Chat | expand **Tool trace** | Every decision is visible: which tool, which arguments, how long. The cards and scores come from the *tool results*, not from the model's text. |
| 6:15 - 7:30 | Chat | type *"Zoek een stage in Antwerpen"* | Answers in Dutch because I wrote in Dutch. Same agent, other language (it also speaks French and German). |
| 7:30 - 9:00 | Chat | type *"Is there a job as an astronaut in Mechelen?"* | When there is nothing, it says so. If a model ever invents a vacancy, the answer is **thrown away** before you see it: links, ids and scores must come from a tool result. |
| 9:00 - 10:30 | Jobs | open **Jobs**, filter *Internship*, tick **Match with my CV**, **Search**; click **Letter** on the best card, *Write the letter* | The Jobs tab needs no model: filters on 24 000 real offers from Le Forem. With the match score each card says why. The letter is short, in the language of the ad, and uses only facts from the CV. (Start the letter, keep talking while it writes.) |
| 10:30 - 11:00 | Tracker | open **Tracker**, move a card to *Applied* | Saved vacancies become a small kanban. |
| 11:00 - 12:30 | tab 2 (model table) | switch to the browser tab with the table | Model selection: we tested six local models in two stages plus separate CV and letter tests. Three Qwen models are about equal; we chose **qwen2.5:7b** because it had no timeouts, was always honest, is the only one that fills a CV profile by itself, and one model for every job needs no slow switching. The three others cannot finish a multi-step chain, and "thinking" mode was four times slower. We also tested the whole application from a fresh clone of the repository: 540 automatic tests and 46 checks with the real model (`docs/test_report.md`). |
| 12:30 - 15:00 | - | - | Questions. For "how does it work inside": tab 3 (architecture). |

The live part is deliberately **about 11 minutes**; the rest is buffer for a slow model.

If the model is slower than planned, **skip the astronaut question first, then the Dutch one** (they are the optional ones). S1 and the Jobs tab are the core.

### Optional extras (30-60 seconds each, only if time is left)

| Extra | Driver does | Speaker says | Notes |
|---|---|---|---|
| **Map** | open **Map**, type a keyword, *Show on map*, click a pin | All current vacancies on a map of Belgium; numbers are groups close together. No model involved. | Needs internet for the *background* only; without it the pins still work and a yellow note appears. |
| **Knowledge question** | in Chat: *"How many hours can a student work in Belgium?"* | It does not guess: it looks the answer up in our own source-cited files (`search_knowledge`), names the file, and tells the student to confirm numbers officially. | ~1-2 min on the CPU. Open the tool trace to show `search_knowledge`. |
| **Watchlist** | in **Jobs** set a filter, open **Watchlist**, *Watch this search*, then *Check* | It remembers what you have seen and reports only what is **new**. There are no automatic alerts: you press Check or ask "anything new?". | A check right after saving reports nothing new, and that is correct. |

---

## 3. When something goes wrong (plan B)

Decide in **10 seconds**. Speaker keeps talking; Backup runs the fix.

| Problem | What the audience sees | Do this |
|---|---|---|
| No first answer after **90 s** | spinner "Thinking... 95 s" | Driver opens **http://127.0.0.1:8000/?demo=1** (the Demo button only exists on this address, so the audience never sees it), clicks **Demo -> Replay** for that scenario. Speaker says it plainly: *"The laptop is slow today, this is a recording of a real run from <date>"* - the screen shows the **REPLAY** label. |
| The model gives a wrong or odd answer | text | Keep calm: *"small local model; that is why the app checks answers against the tool results."* Then **Replay** or move on. |
| Ollama stopped / "Cannot reach Ollama" | red banner (it explains itself) | Backup starts Ollama from the tray; Jobs, Map and Tracker keep working meanwhile - switch to them. Then `python -m app.preflight`. |
| No internet / Wi-Fi gone | nothing - searches use the **local** vacancy list | Carry on. (The status bar shows how old the list is.) On the **Map** tab the background turns plain and a yellow note appears: the pins still work, say so. The GitHub tabs do not load: open `docs\img\model_comparison_table_light.png` instead. |
| Vacancy list empty or very old | badge says *Cached real data* / *Saved snapshot* | Fine: real data, honestly labelled. Say so. |
| The web page freezes or shows an error | browser | Reload the page (F5). Server still down? Backup: `.venv\Scripts\python -m app.main` again; wait for the model name to appear. |
| The whole web app is dead | - | Terminal plan C: `.venv\Scripts\python -m app.agent_minimal` (the 50-line agent from the course) and type the S1 question. Or `python -m app.cli`. |
| Everything is dead | - | Show the screenshots in `docs/img/` and the code on GitHub, and explain the architecture from `docs/architecture.md`. |

**Never**: restart the laptop mid-demo, install anything, or edit code on stage.

---

## 4. Scenarios (the same prompts as in the app's hidden Demo panel)

| ID | Prompt | Tools we expect | Live time |
|---|---|---|---|
| S1 | Find student jobs in Brussels and tell me which one fits my CV best | `search_jobs`, `match_cv` | 2.5 to 4.5 min (measured 150 s to 264 s: when the model forgets the comparison the app asks once more) |
| S2 | Zoek een stage in Antwerpen | `search_jobs` | ~1 min (50 s) |
| S3 | Chercher un job étudiant à Liège | `search_jobs` | ~1 min (79 s) |
| S4 | Is there a job as an astronaut in Mechelen? | `search_jobs` | ~1 min (42 s) |

`python -m app.demo list` shows which ones have a recording. A recording is a **real** run (every token and tool result, with the original timing);
a replay shortens the waits but changes nothing else, and the UI always shows the REPLAY label with the date and the model.

---

## 5. Likely questions

- **Why run locally?** Privacy (the CV never leaves the laptop), no cost, works offline.
- **Where do the vacancies come from?** Le Forem's official open data (CC BY-SA 4.0): about 24 000 current offers, also covering Flanders and Brussels through partner agencies. Adzuna is only a last resort (25 free calls a month).
- **Why not scrape Jobat or VDAB?** They block scripts (HTTP 403); we do not circumvent that.
- **Can the AI invent vacancies?** Small models try. Every answer is checked: links, ids and scores must come from a tool result, otherwise the answer is discarded and the model must search.
- **Why does it say "there may be more vacancies"?** The free official data covers Flanders only partly (Wallonia and Brussels well). The app says so instead of presenting a partial count as a total.
- **Why is it slow?** It runs a 7B model on a laptop CPU (about 5 tokens/s). That is why we warm the model up and compared smaller ones (see the model table).
- **Why not a bigger model or the cloud?** 16 GB of RAM and no GPU; and the CV must stay on the laptop.
- **Can someone trick it?** Honest answer: yes, a plain "ignore your instructions" works on every model we tested (we measured it and tried a prompt rule; it did not help). The agent only has the app's own tools, so it cannot read files or send data, but it can be talked out of its job. The guards that do work are in code: answers must match tool results.
- **How do you know the knowledge answers are right?** They are only as good as the source files; each file names its source and the date it was checked, the agent names the file in its answer and says to confirm numbers with an official source.
- **How did you test it?** `docs/test_report.md`: from a fresh clone of the repository, 540 automatic tests, 91 browser checks, 46 checks with the real model; 14 defects found by these tests, 13 fixed, one open (prompt injection).
- **What is the "agent"?** An LLM in a loop: it decides which tool to call (search, match, letter, tracker), reads the result and decides the next step - at most 6 rounds.
