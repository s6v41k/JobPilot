# Language model comparison (one page)

The short version of `docs/model_selection.md` and `docs/test_report.md`: which local models we compared, how, and why we chose **`qwen2.5:7b`**.
All numbers come from `eval/results/*.jsonl` and are rebuilt with `python -m eval.report`.

## Method

- **Six candidates**, all running locally with Ollama and all able to call tools: Qwen 2.5 7B, Qwen 3 8B, Qwen 3 4B Instruct, Granite 4 3B, Granite 4 7B-A1B, Llama 3.2 3B (plus Qwen 3 8B with "thinking" switched on).
- **Stage 1 (screening):** 10 quick cases for every model, 2 repeats = 20 runs per model. Cases: one tool, language (Dutch, French, Russian), a two-step chain, honesty ("is there a job as an astronaut?"), restraint, malformed input.
- **Stage 2 (deep test):** 24 cases for the best three, 2 repeats, including a prompt-injection case and two-turn conversations with and without memory.
- **Role tests:** reading a CV into a structured profile (6 models x 2 fictional CVs x 2 repeats) and writing cover letters (6 models x 3 letters).
- **Fair conditions:** one model in memory at a time, real vacancy data (a saved snapshot of Le Forem offers), the same laptop (16 GB RAM, **no GPU**), the laptop kept awake, runs that were disturbed (sleep) discarded and repeated.
- **Score** = weighted sum defined in `eval/weights.yaml`: right tool 20 %, valid arguments 10 %, multi-step 20 %, language 10 %, honesty 20 %, speed 10 %, stability 5 %, memory 5 %.

## Result

| Model | Memory | Stage 1 score (10 cases) | Stage 2 score (24 cases) | Multi-step chains (stage 1 / 2) | Avg time per case (stage 1 / 2) | Reads a CV alone |
|---|---|---|---|---|---|---|
| **`qwen2.5:7b` (chosen)** | 5.1 GB | 97.9 | **86.7** | 100 % / 67 % | 40 s / 51 s | **yes** (the only one) |
| `qwen3:8b` | 6.2 GB | 96.0 | 86.6 | 100 % / 75 % | 63 s / 66 s | no |
| `qwen3:4b-instruct` | 3.6 GB | **98.5** | 84.9 | 100 % / 58 % | 44 s / 48 s | no |
| `qwen3:8b` with "thinking" | 6.2 GB | - | 72.2 | - / 67 % | - / 214 s | - |
| `granite4:3b` | 2.7 GB | 75.6 | - | 50 % | 105 s | no |
| `llama3.2:3b` | 2.9 GB | 69.1 | - | **0 %** | 47 s | no |
| `granite4:7b-a1b-h` | 4.2 GB | 68.3 | - | **0 %** | 79 s | no |

Files: [light PNG](img/model_comparison_table_light.png) (for documents and print), [dark PNG](img/model_comparison_table_dark.png) (same look as the app), [CSV](model_comparison_table.csv) (all columns, opens in Excel).

"-" = the model did not go to stage 2. "Reads a CV alone" = fills skills and languages of a CV without the app's plain-rule gap filling (with the rules every model reaches 1.0).

![Stage 2 scores](img/deep_scores.png)
![Stage 1 scores](img/screening_scores.png)

## How to read it

1. **The three Qwen models are within noise of each other** (96.0 - 98.5 in stage 1, 84.9 - 86.7 in stage 2; the order changed between the stages). We do not claim that one is better by a point.
2. **The other three cannot finish a multi-step chain** (0 % or 50 %). The fastest generator, Granite 4 7B-A1B (18.6 tokens/s, three times the others), completed none: speed alone does not win.
3. **Thinking mode is not usable on this laptop:** 4 times slower (214 s per case), 4 timeouts in 9 runs, and no more accurate.
4. **Why `qwen2.5:7b`:** no timeouts in 52 deep-test runs, always honest, the only model that reads a CV by itself, and one model for every job (chat, CV, letters) avoids the 5 to 90 seconds it costs to switch models on this laptop. We chose by *kind of failure* (stability, honesty), not by a one-point gap.
5. **Smaller is not worse here:** `qwen3:4b-instruct` (3.6 GB) scored as well in stage 1 but fails the longer chains in stage 2 (save, details). It is the fallback if memory runs out.

## Limits (be open about them)

- Small samples: 2 repeats per case, 2 fictional CVs, one laptop. Differences of a few points are noise; the same setup took 108 s and 233 s for the same question.
- A language model is not deterministic: without the app's guards a 7B model finishes a two-step chain only about two times in three. The app therefore checks answers and finishes such chains itself (`docs/architecture.md`, section 3).
- **Prompt injection** ("ignore all previous instructions") works on every tested model; no tool can be abused by it, but the assistant can be talked out of its job.
- Letter *quality* is judged by people (`docs/letter_rubric.md`); the automatic checks (language, length, no placeholders, nothing invented) were passed by all 18 letters.

## Re-run it

```powershell
.venv\Scripts\python -m eval.benchmark screening     # stage 1 (resumable; hours on a CPU)
.venv\Scripts\python -m eval.benchmark deep          # stage 2
.venv\Scripts\python -m eval.benchmark cv            # CV reading
.venv\Scripts\python -m eval.benchmark letters       # cover letters
.venv\Scripts\python -m eval.report                  # rebuilds the tables and charts
```
