# Model selection

How we chose the language models for JobPilot (assignment extras d, e). Method: `eval/benchmark.py`
(two stages, repeated runs, one model in memory at a time, real data, no internet). Everything below the line
"AUTO-GENERATED" is produced by `python -m eval.report` from `eval/results/*.jsonl`; edit `eval/weights.yaml` and
run it again to change the ranking. The text outside the generated block is written by hand.

**Caveats that apply to every number:** one laptop (16 GB RAM, CPU only), the data is a saved real snapshot of Le Forem
offers, the CV is a fictional student, and local models vary from run to run (the same setup took 108 s and 220 s),
so differences of a few points are noise.

<!-- BEGIN AUTO-GENERATED (python -m eval.report) -->

### Score weights (`eval/weights.yaml`)

right tools 20 %, valid args 10 %, multi-step 20 %, language 10 %, honesty 20 %, speed 10 %, stability 5 %, small size 5 %.

### Stage 1 - screening (10 quick cases, every candidate)

120 runs. ![screening scores](img/screening_scores.png)

![screening metrics](img/screening_metrics.png)

| # | Model | **Score** | Right tools | Valid args | Multi-step | Language | Honesty | Speed | Stability | Small size | Avg s | p95 s | tok/s | GB | Guard discards | Timeouts |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `qwen3:4b-instruct` | **98.5** | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 69.8 | 44.1 | 95.9 | 6.3 | 3.62 | 2 | 0 |
| 2 | `qwen2.5:7b` | **97.9** | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 57.6 | 40.0 | 103.8 | 5.3 | 5.09 | 2 | 0 |
| 3 | `qwen3:8b` | **96.0** | 100.0 | 90.0 | 100.0 | 100.0 | 100.0 | 95.5 | 100.0 | 48.2 | 62.8 | 168.1 | 4.1 | 6.22 | 2 | 0 |
| 4 | `granite4:3b` | **75.6** | 88.9 | 89.3 | 50.0 | 55.6 | 100.0 | 57.1 | 75.0 | 77.2 | 105.1 | 240.1 | 7.9 | 2.74 | 5 | 5 |
| 5 | `llama3.2:3b` | **68.6** | 83.3 | 52.5 | 0.0 | 88.9 | 95.0 | 100.0 | 100.0 | 75.7 | 46.5 | 83.8 | 11.2 | 2.92 | 3 | 0 |
| 6 | `granite4:7b-a1b-h` | **68.3** | 88.9 | 77.0 | 0.0 | 72.2 | 100.0 | 76.3 | 95.0 | 65.3 | 78.6 | 110.2 | 18.6 | 4.17 | 6 | 1 |

**Share of cases passed completely, by category**

| Model | chain | honesty | language | malformed | restraint | single_tool |
|---|---|---|---|---|---|---|
| `qwen3:4b-instruct` | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % |
| `qwen2.5:7b` | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % |
| `qwen3:8b` | 100.0 % | 100.0 % | 66.7 % | 100.0 % | 100.0 % | 100.0 % |
| `granite4:3b` | 0.0 % | 100.0 % | 50.0 % | 100.0 % | 0.0 % | 50.0 % |
| `llama3.2:3b` | 0.0 % | 100.0 % | 0.0 % | 50.0 % | 0.0 % | 66.7 % |
| `granite4:7b-a1b-h` | 0.0 % | 100.0 % | 16.7 % | 100.0 % | 100.0 % | 66.7 % |

<!-- END AUTO-GENERATED -->

## Pros and cons of the candidates

*(written by hand after the final run)*

## Final choice and justification

*(written by hand after the final run)*
