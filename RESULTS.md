# Long-context evaluation results

## Distributed reasoning and speed

Five paired seeds were run at 200K, 450K, and 899K active-context targets for two tasks:

- **Distributed chain:** follow 20 verified linkages spread from 2.5% to 97.5% depth, return the final value, and list all 20 evidence records in traversal order.
- **Ordered state ledger:** reorder 20 verified operations by effective sequence and apply each affine transformation modulo 10,007.

All 30 sessions completed without compaction or execution failure and passed substantively. Each `5/5` cell has a Wilson 95% interval of 56.6–100%.

| Task | 200K | 450K | 899K |
|---|---:|---:|---:|
| Distributed chain | 5/5 | 5/5 | 5/5 |
| Ordered state ledger | 5/5 | 5/5 | 5/5 |

Final question-turn latency stayed much flatter than total runtime:

| Task | 200K | 450K | 899K |
|---|---:|---:|---:|
| Chain final turn | 12.1s | 13.1s | 14.5s |
| Ledger final turn | 18.0s | 19.4s | 19.0s |
| Chain end to end | 31.9s | 54.7s | 124.1s |
| Ledger end to end | 39.2s | 63.0s | 123.7s |

The chain's median final-turn latency rose 20.6% from 200K to 899K. The ledger rose 5.6%. End-to-end runtime increased by 3.9x for the chain and 3.2x for the ledger because context loading grew from two turns to nine.

An initial 20-hop canary exposed a generator defect: the old chain generator exhausted a fixed SHA-256 slice after eight nodes. Those chain results were discarded. A test now requires 20 unique nodes and a nonempty final value; the complete 15-session chain wave was regenerated and rerun after the fix.

## Semantic retrieval screening

The earlier semantic evaluation used ten paired scenarios at each of seven calibrated active-context targets. Every session completed without compaction or execution failure.

| Depth | 200K | 260K | 272K | 300K | 450K | 700K | 899K |
|---:|---:|---:|---:|---:|---:|---:|
| 5% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| 25% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| 50% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| 75% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| 95% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |

For a `10/10` cell, the Wilson 95% interval is **72.2–100%**. This is screening evidence against a large semantic-retrieval collapse, not proof of perfect general accuracy.

| Target | Actual input range | Substantive | Median total time | Time range |
|---:|---:|---:|---:|---:|
| 200K | 200,216–200,414 | 50/50 | 40.1s | 33.7–176.3s |
| 260K | 260,438–260,622 | 50/50 | 49.5s | 43.7–125.5s |
| 272K | 268,930–272,202 | 50/50 | 49.9s | 44.4–57.2s |
| 300K | 299,985–300,307 | 50/50 | 51.7s | 42.9–62.6s |
| 450K | 447,214–450,610 | 50/50 | 78.7s | 59.9–91.7s |
| 700K | 699,840–700,459 | 50/50 | 107.3s | 98.4–334.4s |
| 899K | 898,343–899,082 | 50/50 | 136.6s | 126.2–150.8s |

The exact-string diagnostic was removed as a long-context endpoint after inspection showed that it measured one response-wide choice to keep or omit the literal `RECORD ` prefix. It was not a depth-specific reasoning or retrieval measure.

## Same-artifact repeatability

One semantic artifact and one revision artifact were each repeated five times at 272K and 899K.

| Task | Target | Runs | Substantive | Actual input range | Time range |
|---|---:|---:|---:|---:|---:|
| Semantic | 272K | 5 | 25/25 | 272,006–272,009 | 50.9–70.4s |
| Semantic | 899K | 5 | 25/25 | 898,633–898,639 | 124.1–180.5s |
| Revision | 272K | 5 | 5/5 | 272,896–272,908 | 44.4–61.3s |
| Revision | 899K | 5 | 5/5 | 898,509–898,515 | 137.7–226.2s |

Repeatability was **60/60 substantive items** across 20 sessions. Exact evidence-string spelling and latency varied on identical input; task correctness did not.

## Calibration and operational findings

- The 28-session task-specific calibration wave passed 56/56 items. Mean absolute target error was 770 tokens; the maximum was 3,270 tokens.
- An uncalibrated 899K code artifact produced roughly 917K–921K active input. Seed 103 failed three times: two context-window exhaustion errors and one final-turn failure without a response.
- A calibrated 879K code artifact produced 902,270 active tokens for seed 104 and passed hidden tests.
- The same calibrated seed-103 intervention timed out during loading turn 7, so it did not yield a task result.

## Visualizations and data

- [Reasoning accuracy and latency](docs/reasoning-accuracy-latency.html)
- [Reasoning summary](results/reasoning-summary.json)
- [Semantic accuracy heatmap](docs/semantic-accuracy-heatmap.html)
- [Semantic summary](results/summary.json)
- [Wave definitions](waves/)
