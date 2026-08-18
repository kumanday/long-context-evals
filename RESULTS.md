# Long-context evaluation results

The primary evaluation used ten paired semantic scenarios at each of seven calibrated active-context targets. Every session completed without compaction or execution failure.

## Primary semantic task accuracy

Each colored cell is `hits/runs`. All five depths were evaluated in every session.

Legend: 🟩 10/10 · 🟨 7–9/10 · 🟧 3–6/10 · 🟥 0–2/10

| Depth | 200K | 260K | 272K | 300K | 450K | 700K | 899K |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 5% | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 |
| 25% | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 |
| 50% | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 |
| 75% | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 |
| 95% | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 | 🟩 10/10 |

For a `10/10` cell, the Wilson 95% confidence interval is **72.2–100%**. The result is strong screening evidence that no large semantic-retrieval collapse occurred; it is not proof of perfect general accuracy.

## Actual context and latency

| Target | Actual input range | Substantive | Strict protocol | Median time | Time range |
|---:|---:|---:|---:|---:|---:|
| 200K | 200,216–200,414 | 50/50 | 15/50 | 40.1s | 33.7–176.3s |
| 260K | 260,438–260,622 | 50/50 | 10/50 | 49.5s | 43.7–125.5s |
| 272K | 268,930–272,202 | 50/50 | 35/50 | 49.9s | 44.4–57.2s |
| 300K | 299,985–300,307 | 50/50 | 30/50 | 51.7s | 42.9–62.6s |
| 450K | 447,214–450,610 | 50/50 | 45/50 | 78.7s | 59.9–91.7s |
| 700K | 699,840–700,459 | 50/50 | 30/50 | 107.3s | 98.4–334.4s |
| 899K | 898,343–899,082 | 50/50 | 30/50 | 136.6s | 126.2–150.8s |

Substantive accuracy was **350/350**. Exact protocol compliance was **195/350** because Codex sometimes returned `SEM-…` instead of `RECORD SEM-…`. That formatting choice varied across both seeds and identical repetitions, while answer and evidence content remained unchanged.

## Same-artifact repeatability

One semantic artifact and one revision artifact were each repeated five times at 272K and 899K.

| Task | Target | Runs | Substantive | Strict runs | Actual input range | Time range |
|---|---:|---:|---:|---:|---:|---:|
| Semantic | 272K | 5 | 25/25 | 2/5 | 272,006–272,009 | 50.9–70.4s |
| Semantic | 899K | 5 | 25/25 | 4/5 | 898,633–898,639 | 124.1–180.5s |
| Revision | 272K | 5 | 5/5 | 4/5 | 272,896–272,908 | 44.4–61.3s |
| Revision | 899K | 5 | 5/5 | 4/5 | 898,509–898,515 | 137.7–226.2s |

Repeatability was **60/60 substantive items** across 20 sessions. Strict formatting and latency varied on identical input; task correctness did not.

## Protocol compliance heatmap

This secondary heatmap shows exact response-format compliance by session. It is intentionally separate from task accuracy.

| Metric | 200K | 260K | 272K | 300K | 450K | 700K | 899K |
|---:|---:|---:|---:|---:|---:|---:|---:|
| Strict sessions | 🟧 3/10 | 🟥 2/10 | 🟨 7/10 | 🟧 6/10 | 🟨 9/10 | 🟧 6/10 | 🟧 6/10 |

## Calibration and operational findings

- The 28-session task-specific calibration wave passed 56/56 items. Mean absolute target error was 770 tokens; the maximum was 3,270 tokens.
- An uncalibrated 899K code artifact produced roughly 917K–921K active input. Seed 103 failed three times: two captured explicit context-window exhaustion and one final-turn failure without a response.
- A calibrated 879K code artifact produced 902,270 active tokens for seed 104 and passed hidden tests.
- The same calibrated seed-103 intervention timed out during loading turn 7 after 300 seconds, so it did not yield a task result. This prevents a same-seed causal claim.

The operational lesson is narrower than the model-quality result: agentic code repair needs more headroom than tool-free retrieval because the final turn adds reasoning, commands, file changes, and test output.

## Visualizations and data

- [Semantic accuracy heatmap](docs/semantic-accuracy-heatmap.html)
- [Strict protocol heatmap](docs/protocol-heatmap.html)
- [Machine-readable summary](results/summary.json)
- [Wave definitions](waves/)

The HTML cells display `hits/runs`, Wilson intervals, and actual-token ranges in their tooltips.
