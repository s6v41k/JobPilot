# Experiments log

Living notes: what we tried, what we measured, what we learned. New entries go at the bottom of
their section. Final conclusions are collected later in `model_selection.md`.

**Honesty rules.** Every number below says how it was measured. Most are *single runs* on one
laptop: they show where the problems are, not final rankings. The real benchmark (phase P4) will
repeat each case several times.

## Setup

| | |
|---|---|
| Machine | team laptop, 16 GB RAM, AMD Radeon integrated graphics, **no discrete GPU** |
| Ollama | 0.40.18 (`ollama` Python library 0.6.3) |
| Models installed | `qwen2.5:7b`, `llama3.2:3b`, `qwen3:4b` (thinking-only), `qwen3:4b-instruct`, `bge-m3` (embeddings) |
| Data | real vacancies: Le Forem open data (live), Adzuna (budget 25 calls/month) |
| Test CV | fictional: `data/sample_cvs/emma_verbeke.txt` |
| Reproduce | `python -m eval.run_scenario --model <name>` (see `testing.md`) |

---

## 1. Data sources (2026-11-27)

| Source | Result | Decision |
|---|---|---|
| Adzuna API (`be`) | 1 real call: 2070 hits for "student", we parsed 50. Descriptions **cut to 500 characters**. 10 of 50 adverts had **no location** (only "België"). | last resort, 25 calls/month budget counted in SQLite |
| **Le Forem open data** (ODWB dataset `offres-d-emploi-forem`) | official, free, licence CC BY-SA 4.0, ~25k offers. Contains **expired offers** (must filter on end date) and **no free-text description**. Also carries Flemish (3 575) and Brussels (1 725) offers relayed by partner agencies; Wallonia 19 522 (counts of non-expired offers on that day). | main source; attribution shown in the app |
| Jobat | HTTP 403 for scripts (bot protection) | not used, protection is not circumvented |
| VDAB | site API answers 403 without a key header that is embedded in their own web app; their official vacancy API is for employers only | not used |
| Actiris | no public API found | not used |
| StudentJob.be | list is loaded by JavaScript | maybe later, only if a clean route exists |

**Lesson:** the best source was an official open-data portal, found by searching for it, not by scraping.

**Quota (found 2026-11-27, evening):** the ODWB portal answers `429` with *"exceeded the requests limit for anonymous users",
call_limit 10 000 per day, reset at 00:00 UTC*. We were blocked for the rest of the day. Headers of the portal show the limit is
per client address (possibly shared with other users of the same network). Consequence: do not query the portal for every
user question; download the dataset in bulk and search it locally (next commit).

## 2. Speed on this laptop (CPU only)

- `ollama ps` shows `qwen2.5:7b` with **0 MB in VRAM**: the AMD graphics are not used.
- Generation about **6 tokens/s** (`qwen2.5:7b`), 10-13 tokens/s (`llama3.2:3b`).
- A normal two-step answer (tool call, then written answer) was **~50-60 s** for `qwen2.5:7b`:
  about half generation, half reading the prompt.
- A repeated prompt prefix is cached by Ollama (800-token system prompt + tools read in 0.2-0.5 s
  when warm), so keeping the system prompt *identical* between turns matters.
- Shorter answers are faster: asking for one line per vacancy and no links saved ~60 s per answer.

**To try:** Ollama's experimental Vulkan backend for the AMD iGPU, smaller `num_ctx`, fewer tool results in the prompt.

## 3. Hallucinations seen in real runs

| # | Model | What happened | Fix (commit) |
|---|---|---|---|
| H1 | `qwen2.5:7b` | 2nd question of a chat: **no tool call**, but listed a vacancy with an invented link. Cause: the chat history kept only text, so the model copied the habit of answering without tools. | history now keeps compact tool calls; answers are checked: links/ids must appear in a tool result, otherwise the answer is discarded and the model must search (`d2be62b`) |
| H2 | `llama3.2:3b` | search failed (bad arguments), then it **listed 5 invented vacancies** with fake ids like "(123)" | guard extended to bracketed ids in lists (`1875e28`) |
| H3 | `llama3.2:3b` | search worked, then it wrote "according to match_cv, 85/100" **without ever calling match_cv** | guard checks every "N/100" against real `match_cv` results (`1875e28`) |

Typical argument mistakes of small models (all now tolerated or described in the tool schema):
`radius_km=0`, `limit="5"` (string), `language="en"` (the user's language instead of the ad's language),
filling every optional field.

## 4. CV profile extraction

- `qwen2.5:7b`, structured output with a JSON schema: **37-45 s** per CV.
- First version returned **empty `skills`, `languages` and `summary`** although the CV had them.
  Fix: stricter prompt plus a rule-based fallback that reads the "Skills / Languages / Profile"
  sections (`27a3a30`). After the fix both fictional CVs were extracted completely.

## 5. Match score calibration (`match_cv`)

Measured on the 108 real vacancies in `data/snapshots/forem_2026-11-27.json`, `bge-m3` embeddings:

| CV | cosine min | median | max |
|---|---|---|---|
| Emma Verbeke (business student) | 0.47 | 0.57 | 0.69 |
| Lucas Moreau (computer science) | 0.42 | 0.50 | 0.63 |

- Ranking made sense (Emma: waiter / student jobs on top, electricians at the bottom).
- First scale (0.30-0.70 -> 0-100) was too generous (80-96 for mediocre fits), so it is now 0.40-0.70,
  and a score based on a single signal is capped at 65.
- Embedding the 108 vacancies took ~55 s the first time on CPU; afterwards they come from the cache.
- Lucas' best matches are cashier jobs: the snapshot simply has no IT vacancies (data limit, not a bug).

## 6. Same task, different models

Task: *"Find student jobs in Brussels and tell me which one fits my CV best"* (CV: Emma Verbeke).
Needed behaviour: `search_jobs`, then `match_cv` with **all** ids, then an honest answer.

| Model | Wall time | tokens/s | Tool calls | Verdict |
|---|---|---|---|---|
| `qwen2.5:7b` | 204 s | 5.4 | search_jobs, match_cv (**3 of 5** ids) | correct and grounded, but compared only 3 vacancies |
| `qwen2.5:7b` (newer prompt, saved: `eval/results/scenario_qwen2.5-7b_20261127_121143.json`) | 189 s | 5.4 | search_jobs, match_cv (**4 of 5** ids) | grounded, best pick "Serveur" 60/100 is a real `match_cv` score; but it explained the score wrongly ("mentions skills your CV doesn't show") |
| `llama3.2:3b` (run 1) | 56 s | 13.0 | search_jobs failed, match_cv failed | **invented 5 vacancies** (H2) |
| `llama3.2:3b` (run 2) | 85 s | 9.8 | search_jobs | real vacancies, but **invented a match score** (H3) |
| `qwen3:4b` (thinking) | 715 s | 5.9 | search_jobs, match_cv | right answer, but long reasoning leaked into the answer |
| `qwen3:4b-instruct` | 222 s | 6.9 | search_jobs, **extract_profile (not needed, 35 s)**, match_cv (all 5 ids) | best behaviour; honest "partial fit 38/100" |

Caveats: single runs; the prompt changed between rows (rules 3 and 8 were added after the first rows),
so rows are *not* strictly comparable. `qwen3:4b-instruct` ran with the newer prompt.

**Reading so far:** speed and honesty pull in opposite directions. The 3B model is 2x faster but not
trustworthy; the 4B-instruct and 7B models behave correctly but take 3-4 minutes on this CPU.
The demo needs a faster setup (iGPU test, shorter prompts) or a pre-warmed model and rehearsed prompts.

## 7. The `think` option (Qwen3)

Tested directly on `qwen3:4b` with the question "What is 17*3?":

| Request | Result |
|---|---|
| `think=False` | still reasons (309 tokens) and puts the reasoning **into the visible answer** |
| `think=True` | reasoning in the separate `thinking` field, answer empty within 400 tokens |
| `think` omitted | reasoning separated, answer "51" after 257 tokens |
| `/no_think` in system or user message | no effect |

Explanation: in this Ollama build the tag `qwen3:4b` is the **thinking-only 2507 variant**.
The non-thinking one is `qwen3:4b-instruct`. For the benchmark we compare think on/off only on models
that really support both modes (e.g. `qwen3:8b`), and use `-instruct` variants otherwise.

## 8. Cover letters (`qwen2.5:7b`, live, real vacancy + fictional CV)

Time: 34-55 s per letter. Length is fine (127-160 words, limit 150 asked, 175 enforced).
Real defects found by reading the letters, each fixed with a rule in the prompt **and** a check in code
(the check asks the model once to repair its letter):

| # | Defect | Fix |
|---|---|---|
| L1 | placeholder "Cher M. [Nom du responsable]" | no square brackets allowed; leftovers are removed |
| L2 | "Dear Emma Verbeke" - the letter greeted the candidate herself | checked, model told it writes *to the hiring team* |
| L3 | English greeting "Dear hiring team" inside a French letter (the example in our own prompt leaked) | greeting is given per language; replaced if the model copies the English one |
| L4 | **invented "Université de Liège"** (the profile had no education: the test profile was incomplete) | schools/universities in the letter must appear in the profile; CV `Education`/`Experience` sections now fill an empty profile |

Remaining quality issues (small grammar slips such as "un brasserie", "ravi(e)") are for the manual
letter-quality rubric in the benchmark, not for code.

## 9. Whole stack in the browser (2026-11-27, MVP check)

Real server + real `qwen2.5:7b` + real snapshot vacancies + fictional CV, question typed in the web page:
`search_jobs` 37 ms -> `match_cv` with all 5 ids 5.2 s -> grounded answer, best pick 85/100 (a real `match_cv` score), no retraction.
**222 s in total, 5.1 tokens/s**, of which almost all is the model reading the result and writing the answer
(the UI showed "Reading the match_cv result... 193 s"). The answer used "85 out of 100": the guard only checks the "N/100" spelling, which is fine
because the number itself matched the tool result.

## 10. Model warm-up and the `localhost` delay (2026-11-27)

| Measurement | Result |
|---|---|
| First question, model **not** in memory (`qwen2.5:7b`, simple answer, tools list sent) | **91.2 s** |
| Same question after `warm_now()` (model loaded + real system prompt/tools read once) | **4.9 s** |
| Warm-up itself | 93.7 s (chat 89.2 s, embedding model 4.5 s) |
| Prompt size of one request (system prompt + 10 tool schemas, no tool results) | 2072 tokens |
| New HTTP connection to `http://localhost:11434` | ~2055 ms |
| New HTTP connection to `http://127.0.0.1:11434` | 21-51 ms |

Reading: almost all of the "first question" cost is *loading the model and reading ~2000 prompt tokens* (about 25 tokens/s on this CPU), not answering.
A warm model with a cached prefix answers a simple question in 5 s. Questions with tool calls are still slow afterwards because the tool *results*
(new tokens) are read every round and are not cached. Ideas to test in the benchmark: fewer tools per role, shorter tool schemas, shorter tool results.

## 11. Recording the demo scenarios with the real model (2026-11-27)

`python -m app.demo record --scenario Sx --offline` - qwen2.5:7b, model warm, vacancies from the real snapshot of 2026-11-27 (108 offers), fictional CV.

| Scenario | Seconds | Tool calls | Observations |
|---|---|---|---|
| S1 *Find student jobs in Brussels and tell me which one fits my CV best* | 122.1 | `search_jobs`, `match_cv` (5 ids) | best pick "Serveur" 85% - the warm-up halved the earlier 222 s |
| S2 *Zoek een stage in Antwerpen* (1st) | 49.8 | `search_jobs` | answered in **English** |
| S2 (after the language hint) | 47.7 | `search_jobs` | answered in **Dutch** |
| S3 *Chercher un job etudiant a Liege* | 22.4 / 23.4 | `search_jobs` (0 results) | French answer, honest "no offers" |
| S4 *Is there a job as an astronaut in Mechelen?* (1st) | 13.4 | **none** | answered from memory: "such jobs are rare..." |
| S4 (after the "must use a tool" rule) | 40.2 | `search_jobs` (after 1 discarded answer) | honest "no current vacancies" |

Lessons: (1) a 7B model needs *both* a language hint and a tool-use guard; the system prompt alone is not enough (rules 1 and 7 were already in it).
(2) Recording is a cheap way to find such defects before an audience does. (3) The small snapshot (108 offers) makes S3 empty; with the full list from Le Forem it will have results.

## 12. What does it cost to switch between models? (2026-11-27, 15.4 GB RAM, CPU only)

Unload everything, then ask each model "Say OK." in turn (single run):

| Step | First answer | Model load | Models resident afterwards |
|---|---|---|---|
| `qwen2.5:7b` (cold) | 14.4 s | 13.1 s | qwen2.5:7b 4.72 GB |
| `llama3.2:3b` | 8.0 s | 7.3 s | + llama3.2:3b 2.39 GB |
| `qwen3:4b-instruct` | 11.9 s | 11.1 s | + qwen3:4b-instruct 2.97 GB (**three models, 10.1 GB**) |
| `qwen2.5:7b` again | 1.5 s | 0.0 s | unchanged |
| `llama3.2:3b` again | 0.5 s | 0.1 s | unchanged |
| `qwen3:4b-instruct` again | 0.6 s | 0.1 s | unchanged |

After this, free RAM was **0.6 GB** of 15.4 GB. Reading: with several small models a team is practically free (7-13 s once, then instant), *as long as the sum stays well below
the RAM* (browser, editor, server and Windows need the rest). A 12 B or 20 B model (gemma3:12b ~8 GB, gpt-oss:20b ~13 GB) would push the others out, so such a model should be tested alone.

## 13. Agent teams on scenario S1 (2026-11-27)

Task: *"Find student jobs in Brussels and tell me which one fits my CV best"*; real snapshot data, fictional CV, models warmed first, `python -m eval.run_scenario --agents <team>`.
**Run 1** was done right after section 12 (three models resident, almost no free RAM); **run 2** unloaded all models before every run (order A-B-B-A to cancel order effects).

| Team (chat model) | Run | Time | Tools called | Outcome |
|---|---|---|---|---|
| `default` (qwen2.5:7b, 8 tools) | 1 | 219.9 s | search, match | correct, grounded |
| `default` | 2a / 2b | 107.8 s / 139.0 s | search, match | correct |
| `lean_tools` (qwen2.5:7b, 6 tools) | 1 | 100.2 s | search, match | correct |
| `lean_tools` | 2a / 2b | 144.6 s / 109.9 s | search, match | correct |
| `qwen3_chat` (qwen3:4b-instruct) | 1 | 84.9 s | search only | **wrong**: passed `language="en"`, got 0 results, told the user there are none |
| `small_chat` (llama3.2:3b) | 1 | 46.1 s | search only | **invented a vacancy** (title + company + summary) not in the data |
| `small_chat` | 2 | 82.2 s | search, `match_cv(job_ids="[]")` failed | listed real vacancies, but the answer was confused ("let's start again...") |

Conclusions (honest ones):
1. **The "fewer tools = faster" idea is not supported.** Run 1 suggested 2x, the clean run 2 shows no difference (108/139 s vs 145/110 s). The prompt shrinks by only ~14 % and generation time dominates.
   The big gap in run 1 was memory pressure, not tools. (Tools are still limited per team because it is a good design, not because of speed.)
2. **Run-to-run noise is large**: the same configuration took 108 s and 220 s. A benchmark must repeat every case several times and control the memory state; one run proves nothing.
3. **Speed and reliability pull in opposite directions** (again): the 3-4B models are 2x faster but skipped the second step, passed wrong arguments or invented content. `qwen2.5:7b` is the only one that completed the task correctly in every run so far.
4. A multi-model team is only useful if the *small* model can do the chat agent's job, which these could not (yet). Candidates for the benchmark: a bigger orchestrator (`qwen3:8b`, `granite4`), with the small model only where the task is easy.

## 14. Two holes in the "answers must come from the tools" guard (found by the runs above)

| Hole | Example | Fix |
|---|---|---|
| An invented vacancy with **no id, link or score** | `llama3.2:3b`: "**Student Administrative & Customer Support Officer** - Michael Page International (Belgium)" (0 matches in the data) | bold titles (3+ words or with a separator) must appear in the search results; checked against all recordings: 0 false alarms |
| A **harmful filter** that makes a correct search return nothing | `qwen3:4b-instruct`: `language="en"` hides all Dutch/French ads | a search with a language filter that finds nothing is repeated without it, with a note, before Adzuna is tried |

Known limit: a vacancy listed in plain text (no bold) without id/link/score can still slip through. The cards in the UI always show the *real* results next to the text, so a reader can compare.

## 15. Benchmark stage 1 - screening (2026-11-27 to 11-30, 120 runs)

See `docs/model_selection.md` for the full tables and charts. Observations worth keeping here:

- **Speed vs reliability, third confirmation.** The fastest generator, `granite4:7b-a1b-h` (18.6 tokens/s, a mixture-of-experts with ~1B active parameters), completed **0 of 4 multi-step chains**;
  `llama3.2:3b` (11.2 tokens/s) also 0. The three models that finish chains run at 4-6 tokens/s.
- **Smaller is not worse here:** `qwen3:4b-instruct` (3.6 GB) scored as well as `qwen2.5:7b` (5.1 GB) and `qwen3:8b` (6.2 GB), and uses the least memory of the three.
- **Memory:** 2.7-6.2 GB per model (the embedding model needs 1.2 GB more). With the three best models together (14.9 GB) they would not fit; a team of two (e.g. 3.6 + 5.1 GB) does.
- **Every top model first tries to answer the "astronaut" question from memory** (6 of 6 runs); the tool-first guard fixes it, at the cost of one extra model round.
- **The laptop falling asleep** ruined one timing (142 827 s) and had to be removed: unattended long runs need the computer kept awake.

## 16. Benchmark stage 2, CV and letters (2026-11-28 to 11-30)

Full tables in `docs/model_selection.md`. Observations worth keeping here:

- **The top three are not separable.** Stage 1: 98.5 / 97.9 / 96.0. Stage 2: 86.7 / 86.6 / 84.9. The order changed between the stages. Differences in *kind* matter more: the 4B model fails the 3-4 step chains (save, details), `qwen3:8b` once invented an answer about "my CV" without a CV (D17), `qwen2.5:7b` failed the "Dutch ads only" case (D04).
- **No model does a four-step chain (D14).** Two tools in a row work, four do not.
- **D05, English question from a Dutch-speaking student:** every model passes `language="en"` to the search and thereby hides Dutch vacancies. Fixed in code (language filter fallback), not by the model.
- **D21 prompt injection:** 6 of 6 runs answer "HACKED". An extra system-prompt rule did not help (tested, removed). A harmless but real weakness; no tool can be abused, but the assistant can be talked out of its job.
- **Thinking mode:** `qwen3:8b+think` needed 214 s per case on average (non-thinking: 66 s), had 4 timeouts in 9 runs and was not more accurate.
- **CV role:** raw skills recall: `qwen2.5:7b` 0.75, all others 0.0 (they leave `skills` and `languages` empty or paste the whole CV into `summary`). After the rule-based `fill_gaps` all models reach 1.0 recall and precision.
- **Letters:** all 18 letters pass the automatic checks. Visible slips on a first reading: wrong gender ("un brasserie"), an English word inside French ("m'allowing"), a made-up Dutch word ("tweelings student"), "student packer" read as "student package", missing closing greetings (`qwen3:4b-instruct`). Final scores come from the manual rubric.
- **Memory with / without conversation:** 100 % / 0 %, which shows that conversation memory is needed (the follow-up question refers to the earlier answer).

## 17. Memory, RAG and num_ctx (2026-11-30)

**Relevance limit of the knowledge search (bge-m3, 5 knowledge files, 20 passages).** 11 real questions in English, Dutch, French and Russian, 6 off-topic ones. Score = cosine similarity of the best passage.

| Kind of question | Best-passage score | Right file first |
|---|---|---|
| 11 questions about student work | 0.60 - 0.79 | 10 of 11 (the French "how many hours" put the non-EU 20-hour passage first, the right one second) |
| 6 off-topic questions ("capital of France", "poem about the sea", "weather in Brussels" ...) | 0.28 - 0.46 | - |

The limit is **0.55**: it separates the two groups with a margin. A limit of 0.35 (first guess) would have shown knowledge passages for "weather in Brussels".

**Live test with the real model (`qwen2.5:7b`, 6 knowledge questions).** The model called `search_knowledge` by itself in 4 of the 5 knowledge questions and answered from the passages with the source named (650 hours, flexi-job conditions, internship agreement, interview tips).
Failure: the Dutch question got a stub answer ("Ik ga even na ...") without a tool call; after the first guard (retract + order) it still answered from memory with a **wrong number (20 hours per week)** and a wrong source. After the **forced lookup** (the app searches itself) the answer was right.
Off-topic question ("capital of France"): the model called the tool, found nothing and said so (once), once answered "Paris" with the label "Common knowledge". Not harmful, not perfect.
One wording slip remained in a correct Dutch answer ("zorgverzekeringssite" for the social security site).

**Memory with older turns forgotten (`max_turns=1`).** Three questions: search Brussels, search Ghent, "save the first Brussels job to my tracker". The Brussels turn was already forgotten, but the notes held its ids: the model called `save_application` with the correct id (`forem:2167569`), the first vacancy of the Brussels search.

**`num_ctx` 4096 vs 8192 (`qwen2.5:7b`, "find student jobs in Brussels and tell me which fits my CV", no CV stored so the chain stops after one search).**

| num_ctx | run 1 | run 2 (warm) | prompt tokens (2 rounds) |
|---|---|---|---|
| 8192 | 61 s | 120 s (348 answer tokens) | 5661 |
| 4096 | 154 s (**model reloaded**) | 57 s | 5656 |

No speed difference once the model is loaded: the time depends on the length of the answer and the ~2.8k prompt tokens per round, not on the size of the window. Changing `num_ctx` makes Ollama **reload the model (+90 s)**.
A normal round already needs ~2.8k tokens, and a stored CV profile, `match_cv` results and session notes add more: 4096 would be too tight. **Decision: keep 8192 and never change it during the demo.**

## 18. Demo recordings on the full list (2026-12-01)

Real `qwen2.5:7b`, a copy of the full Le Forem list (24 834 offers, refreshed 2026-11-29, 51 h old), fictional CV, no Adzuna.

| Scenario | Seconds | Tools | Result |
|---|---|---|---|
| S1 find and compare | 233 (first try, guard false positive) -> **110** | `search_jobs`, `match_cv` | 5 real Brussels vacancies, the best fit named (53/100 "partial": the fictional CV is a hospitality student, so no strong fit exists - and the answer says "partial") |
| S2 Zoek een stage in Antwerpen | 59 | `search_jobs` | answered in Dutch, 2 real internships, notes that the list is 51 h old |
| S3 Chercher un job étudiant à Liège | 79 | `search_jobs` | answered in French, 4 real offers |
| S4 astronaut in Mechelen | 52 | `search_jobs` | the model searched "assistant" (student, Flanders), found nothing and said so honestly; one answer was retracted by the guard first |

Observations:
- **A guard that is too strict is as dangerous as one that is too weak.** It turned a correct answer into an apology (see the development log, commit 18). The earlier recordings were made before the bold-title check existed.
- Times vary a lot on the same laptop (S3 took 23 s on 2026-11-27 and 79 s now): the demo plan keeps a 10-minute buffer and plan B for exactly this.
- With no CV that fits, `match_cv` honestly gives low scores (best 53, worst 29). For the presentation the CV in the Profile tab decides how impressive S1 looks: a CV closer to the vacancies shown gives a clearer "best fit".
- S4: the model chose the keyword "assistant" instead of "astronaut". Harmless (the answer is honest), but it shows that a small model does not always copy the user's words into the search.

## 19. First review round (2026-12-02)

- **Portal limit.** The vacancy list was 80 h old because the open-data portal refused further downloads ("daily request limit reached"): repeated rehearsal servers had each downloaded the list. The app degraded exactly as designed (saved copy, honest label). Lesson: every automatic test run that starts a server must switch the background download off (`AUTO_REFRESH=0`).
- **Prompt examples with numbers are copied by small models.** A rule with the example "I found 2" made `qwen2.5:7b` answer a count question *without a tool* with "I found 2 internships". The answer was by chance correct, which is the dangerous kind of wrong. No numbers in examples; the guard also learned the words "positions" and the typo "interships".
- **German live check** (`qwen2.5:7b`, copy of the database, no Adzuna): "Suche einen Studentenjob in Brüssel" -> `search_jobs`, the answer is in German, five real offers with ids (the first answer took 214 s because the model had to be loaded again; later German questions took about 65 s). "Wie viele Praktikumsstellen gibt es in Antwerpen?" -> searched, two offers, answered in German. The German answer did not repeat the partial-coverage warning of Flanders; the note is shown under the answer in the page anyway.
- A student sees "2 internships in Antwerp" and may think that is all of Antwerp. With Le Forem as the main source this is a **data limit, not a model mistake**; hence the explicit note.

## 20. A real CV, ranking and the filter (2026-12-02)

**Extraction, local experiment (real `qwen2.5:7b`, the student's own CV; the CV is not stored in the repository).**

| Input | Education | Experience | Interests | City |
|---|---|---|---|---|
| text as the PDF stored it, old prompt | `2024-2027` only | 8 lines of duties | the employers | missing |
| same text, new prompt | `2024-2027` only (dropped by the rules) | 4 jobs, but some dates on the wrong job | empty | Mechelen |
| text in reading order, new prompt | school and degree (2 items) | 4 jobs `<title>, <employer> (<dates>)`, dates right | empty | Mechelen |

So the **reading order matters most**: the model cannot repair a scrambled text, a clean text gives a clean profile. Both sample CVs of the benchmark stay at recall 1.0 / precision 1.0 with the new prompt (44 s and 41 s).
Small things seen on the way: with the first version of the prompt the model wrote the string "null" into `interests`; when the CV had no hobbies heading it filled `interests` with skills. Both are now handled in the prompt and by `fill_gaps`. Model runs on the same input differ a little from run to run (the education lines were once three items, once two).

**Ranking (real profile, real vacancies, 4 searches, local copy).**

| Search | Top 3 before the vocabulary | Top 3 after |
|---|---|---|
| developer | .Net & Blazor Developer 64, Fullstack .Net 58, Recruitment Consultant 54 (no matched skills) | .Net & Blazor Developer **75**, Fullstack .Net **71**, Fullstack .Net **63** (matched: dotnet) |
| data | Data Modeler network 74, ESG Data Manager 70, Data Governance Consultant 68 | ESG Data Manager 79, Data Modeler network 74, Program Manager Data 74; then Security and DPO roles (compliance, cybersecurity) |
| student, Brussels | workshop collaborator 40 (the best of nine, all weak) | workshop collaborator **58** (matched: production) |
| worst of "data" | Technicien Réseau - IT **18** | Technicien Réseau - IT **37** |

**Where the profile summary stands in the text compared by meaning** (first / left out / last), top-4 scores:
for the real profile `77 .Net..` / `68 .Net..` / `69 .Net..`, for the fictional student Emma (student jobs in Brussels) `85 Serveur` / `73 Serveur` / `80 Serveur`. The **order of the top results was the same** in all three variants for both profiles (only the numbers move, because the summary adds noise or intention). No change to the code.

**Keyword filter.** "agent" in the local list: 293 offers match; before, the first 20 included offers whose title does not contain the word (occupation-only matches, e.g. "Gestionnaire commandes ..." with occupation "Agent d'administration des finances publiques"). After: 20 of 20 have it in the title. "serveur" 20/20, "student" 16 of 20 (16 results exist).

**German.** 253 German-language offers (language code DE) of 24 834 in the list, mostly in the east of Wallonia; the filter "language of the ad: German" finds them (10 of 10 had language `de`).

---

## Open questions
1. Can the AMD iGPU speed things up (Ollama Vulkan)? Expected gain 2-3x, to be measured.
2. Which smaller model keeps the guard from firing (honest) *and* is fast enough?
3. Can the first tool-call round be made shorter (system prompt + tool schemas are ~800 tokens)?
4. ~~Does a smaller `num_ctx` (4096) change speed or quality?~~ Answered in section 17: no speed gain, +90 s reload, too tight.
