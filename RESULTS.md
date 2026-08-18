# Screening results

All 84 sessions completed without compaction or execution failure. The tables below show strict accuracy across three seeds. See [REPORT.md](REPORT.md) for substantive scoring, interpretation, and limitations.

Legend: 🟩 100% · 🟨 67% · 🟧 33%

## Five-hop chain

| Depth | 200K | 260K | 272K | 300K | 450K | 700K | 899K |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 50% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% |

## Code repair

| Depth | 200K | 260K | 272K | 300K | 450K | 700K | 899K |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 50% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% |

## Revision tracking

| Depth | 200K | 260K | 272K | 300K | 450K | 700K | 899K |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 50% | 🟨 67% | 🟨 67% | 🟨 67% | 🟨 67% | 🟨 67% | 🟩 100% | 🟧 33% |

Revision strict misses were exact-key formatting errors. Substantive accuracy was 21/21 because the answers and complete audit trails were correct.

## Semantic retrieval

| Depth | 200K | 260K | 272K | 300K | 450K | 700K | 899K |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 5% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% |
| 25% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% |
| 50% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% |
| 75% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% | 🟩 100% |
| 95% | 🟩 100% | 🟨 67% | 🟩 100% | 🟨 67% | 🟨 67% | 🟨 67% | 🟩 100% |

## Aggregate accuracy

| Task | Strict | Substantive |
|---|---:|---:|
| Semantic retrieval | 101/105 (96.2%) | 101/105 (96.2%) |
| Five-hop chain | 21/21 (100%) | 21/21 (100%) |
| Revision tracking | 14/21 (66.7%) | 21/21 (100%) |
| Code repair | 21/21 (100%) | 21/21 (100%) |
| **Total** | **157/168 (93.5%)** | **164/168 (97.6%)** |

For color encoding, actual-input tooltips, and responsive horizontal scrolling, open the [HTML heatmap](docs/screening-heatmap.html). The source data are in [results/summary.json](results/summary.json).
