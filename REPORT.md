# Beyond 272K: a validity-corrected Codex long-context evaluation

**Publication date:** August 18, 2026<br>
**Model:** GPT-5.6 Sol, low reasoning effort<br>
**System under test:** genuine persisted Codex CLI sessions<br>
**Code and aggregate data:** [github.com/kumanday/long-context-evals](https://github.com/kumanday/long-context-evals)

## Revision notice

This report supersedes the original v1 screening report and withdraws its `164/168` substantive-accuracy claim.

An audit prompted by suspicious heatmap variance found that the evaluator—not the model—created the four reported semantic failures. The 5% and 95% questions had identical clue signatures but expected different answers from two records both marked authoritative. The audit also found that revision and evidence-format differences were being presented as task failures, and that requested artifact sizes were being compared as though they were actual active-context sizes.

The corrected v2 evaluation was regenerated and rerun from scratch. It adds artifact oracles, paired scenarios and filler, task-specific active-context calibration, distinct substantive and protocol metrics, randomized schedules, resumable status, Wilson intervals, and same-artifact repetition.

## Executive summary

The v2 primary evaluation used ten paired semantic scenarios at each of seven calibrated active-context targets: 200K, 260K, 272K, 300K, 450K, 700K, and 899K. Each session contained five unique semantic questions at 5%, 25%, 50%, 75%, and 95% depth.

- Sessions: **70/70 valid and uncompacted**
- Substantive task accuracy: **350/350**
- Every length-by-depth cell: **10/10**
- Wilson 95% interval for each `10/10` cell: **72.2–100%**
- Exact protocol compliance: **195/350**
- Actual active input: **200,216–899,082 tokens**

The same semantic and revision artifacts were also repeated five times at 272K and 899K:

- Sessions: **20/20 valid and uncompacted**
- Substantive task accuracy: **60/60**
- Strictly formatted sessions: **14/20**
- Latency range: **44.4–226.2 seconds**, despite identical inputs within each cell

These results provide stronger evidence against a large semantic-retrieval quality cliff at 272K in this harness. They do not establish perfect general long-context performance. Ten successes imply a wide 72.2–100% per-cell confidence interval, and the tasks remain synthetic.

The evaluation also found a real operational boundary. Uncalibrated 899K code artifacts produced roughly 917K–921K active input and repeatedly exhausted the remaining context during agentic tool use. Task-specific calibration reduced the artifact to 879K, producing about 902K active input and allowing an independent 899K code case to pass. A same-seed calibrated intervention later timed out during loading, so the operational result remains a headroom and latency warning, not a clean same-seed causal experiment.

## 1. Configuration and client limits

OpenAI documents GPT-5.6 Sol with a 1,050,000-token context window and 128,000 maximum output tokens. Its model page treats 272K as a pricing breakpoint: requests above 272K input are priced at higher multipliers. The current public documentation does not describe 272K as a quality ceiling.

The local Codex model catalog introduced a separate client constraint. During this work, the remotely refreshed entry advertised:

| Field | Value |
|---|---:|
| Default `context_window` | 272,000 |
| `max_context_window` | 872,000 |
| `effective_context_window_percent` | 95% |

That produced 258,400 usable tokens by default and 828,400 at the cached maximum. A separate local evaluation catalog set both context fields to 1,050,000 for GPT-5.6 Sol, Terra, and Luna. With the same 95% effective factor, Codex reported 997,500 usable tokens.

```toml
model = "gpt-5.6-sol"
model_context_window = 1_050_000
model_auto_compact_token_limit = 900_000
model_catalog_json = "/absolute/path/to/models-1m.json"
```

The harness raised the compaction threshold to 990,000 for evaluation turns. Every quality result in v2 records the runtime-reported model window, actual input, compaction count, and tool-policy validity. Configuration files alone are not accepted as evidence that a larger window took effect.

## 2. Why v1 was invalid

### 2.1 The semantic generator produced contradictory items

V1 used four semantic place/method/project combinations for five depths. Modular indexing caused the first and fifth questions to be identical. For example, one seed asked twice:

```text
Who led the waterway records initiative in the town named for a crossing
toward the north where the team questioned the people caring for the site?
```

The 5% record and 95% record supplied different people, and both said they were authoritative. The `SEM-*` labels appeared only beside the questions, not in the archive. Therefore the model had no rule that uniquely mapped the two labels to the two records.

Every reported semantic “failure” selected the other matching authoritative record. Those cells measured how Codex resolved an underspecified pair, not whether it retrieved a unique fact.

### 2.2 Revision failures were prompt-format failures

The v1 revision prompt displayed this example:

```json
{"answers":[{"key":"POLICY","answer":"STATUS","evidence":["RECORD ..."]}]}
```

Seven responses copied `POLICY` while returning the correct generated status and all five correct records in order. Substantive revision accuracy was already 21/21; the irregular 67%/100%/33% strict heatmap was not a reasoning pattern.

### 2.3 Correct evidence was rejected for harmless formatting

Codex sometimes returned:

- `SEM-00000066-01` instead of `RECORD SEM-00000066-01`, or
- the correct record ID followed by the record text.

V1 required the evidence list to equal the bare expected strings exactly, so correct answers and complete ordered evidence could score zero. V2 canonicalizes the optional `RECORD ` prefix and ignores record text after the ID for substantive scoring. Exact formatting remains available as a separate protocol metric.

### 2.4 Requested artifacts were not actual context sizes

A requested 272K artifact produced roughly 292K–304K active input in v1. The supposed 260K/272K/300K boundary comparison therefore did not actually place all rows around 272K active context.

V2 calibrates artifact size separately for each task. The 28-session calibration wave achieved:

- Mean absolute target error: **770 tokens**
- Maximum absolute target error: **3,270 tokens**
- Valid sessions: **28/28**
- Substantive items: **56/56**

## 3. Corrected evaluation design

### 3.1 Artifact validity oracle

Before a semantic artifact can be saved, the harness now verifies:

- every question has a unique place/method/project signature;
- each signature has exactly one authoritative record;
- the oracle answer and evidence match the manifest;
- expected keys and evidence IDs are unique and appear exactly once;
- revision prompts contain the exact generated response key.

A static audit generated and checked 800 manifests across 100 seeds, four tasks, and two paired lengths. All passed.

### 3.2 Paired scenarios and filler

Within a seed, task facts, answers, controlled hard negatives, record IDs, and questions are identical across context lengths. Filler uses a deterministic `(seed, segment, slot)` identity. The shorter artifact's filler in each depth segment is an exact prefix of the longer artifact's filler.

This common-random-numbers design removes the v1 confound where changing context length also changed the task instance and background composition unpredictably.

### 3.3 Actual-context calibration

Wave columns now represent desired active-context targets. Each task has an artifact-size table derived from the canary and verified by the calibration wave.

For example:

| Desired active input | Semantic artifact | Chain artifact | Revision artifact | Code artifact |
|---:|---:|---:|---:|---:|
| 200K | 174K | 173K | 174K | 166K |
| 272K | 247K | 246K | 248K | 239K |
| 700K | 685K | 679K | 685K | 676K |
| 899K | 888K | 881K | 888K | 879K |

Every result retains both the artifact target and the actual input reported by Codex.

### 3.4 Two accuracy metrics

- **Substantive task accuracy:** correct answer and correct ordered evidence IDs after conservative record-ID normalization.
- **Strict protocol accuracy:** exact key, answer, and evidence strings.

Compaction, timeouts, context exhaustion, nonzero CLI exits, malformed output, forbidden tool use, and task errors remain distinct states. Operational failures never enter the task-accuracy denominator.

### 3.5 Randomized, resumable execution

Wave definitions commit the seed list, repetitions, context targets, calibration table, and schedule seed before execution. The runner shuffles the complete Cartesian schedule deterministically, writes an atomic `wave-status.json` after every job, and appends decision events to `wave-events.jsonl`.

Existing failures are never silently rerun. A repeated attempt requires a separately labeled repetition or wave.

## 4. V2 experiments

| Experiment | Sessions | Purpose |
|---|---:|---|
| Static generator audit | 800 manifests | Reject ambiguity and broken pairing without model calls |
| Paired canary | 36 | Exercise all tasks at 200K, 272K, and uncalibrated 899K |
| Task calibration | 28 | Map artifact sizes to seven actual-context targets |
| Primary semantic replication | 63 | Nine new paired seeds across all seven targets |
| Calibration semantic seed | 7 | Independent tenth seed for the primary semantic matrix |
| Focused repeatability | 20 | Five identical repetitions for semantic and revision at 272K/899K |
| Operational code probes | 3 uncalibrated + 2 calibrated | Characterize 899K code headroom and failure modes |

All model calls used genuine `codex exec` and `codex exec resume` sessions. Semantic, chain, and revision loading and final turns prohibited tools. Code tasks allowed workspace tools only during the final repair turn and were graded by hidden Python tests.

## 5. Primary semantic results

### 5.1 Length-by-depth matrix

Every v2 primary cell was 10/10 substantively correct.

| Depth | 200K | 260K | 272K | 300K | 450K | 700K | 899K |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 5% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| 25% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| 50% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| 75% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| 95% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |

The Wilson 95% confidence interval for each cell is 72.2–100%. The lower bound is the important restraint: ten successes rule out a very poor success rate, but they do not precisely locate a rate near 100%.

### 5.2 Actual inputs and latency

| Target | Actual input range | Substantive | Median time | Time range |
|---:|---:|---:|---:|---:|
| 200K | 200,216–200,414 | 50/50 | 40.1s | 33.7–176.3s |
| 260K | 260,438–260,622 | 50/50 | 49.5s | 43.7–125.5s |
| 272K | 268,930–272,202 | 50/50 | 49.9s | 44.4–57.2s |
| 300K | 299,985–300,307 | 50/50 | 51.7s | 42.9–62.6s |
| 450K | 447,214–450,610 | 50/50 | 78.7s | 59.9–91.7s |
| 700K | 699,840–700,459 | 50/50 | 107.3s | 98.4–334.4s |
| 899K | 898,343–899,082 | 50/50 | 136.6s | 126.2–150.8s |

The median rises with context, but latency is noisy. A 200K session took 176 seconds and a 700K session took 334 seconds, far outside their neighboring runs. Latency should therefore be summarized with distributions, not a single mean or a monotonic narrative.

### 5.3 Protocol compliance

Substantive accuracy was 350/350, but strict compliance was only 195/350:

| Target | Strict | Substantive |
|---:|---:|---:|
| 200K | 15/50 | 50/50 |
| 260K | 10/50 | 50/50 |
| 272K | 35/50 | 50/50 |
| 300K | 30/50 | 50/50 |
| 450K | 45/50 | 50/50 |
| 700K | 30/50 | 50/50 |
| 899K | 30/50 | 50/50 |

The non-monotonic strict pattern is precisely the suspicious variance that motivated v2. Inspection and same-artifact repetition show that it is evidence-prefix formatting, not retrieval quality.

## 6. Same-artifact repeatability

| Task | Target | Runs | Substantive | Strict runs | Time range |
|---|---:|---:|---:|---:|---:|
| Semantic | 272K | 5 | 25/25 | 2/5 | 50.9–70.4s |
| Semantic | 899K | 5 | 25/25 | 4/5 | 124.1–180.5s |
| Revision | 272K | 5 | 5/5 | 4/5 | 44.4–61.3s |
| Revision | 899K | 5 | 5/5 | 4/5 | 137.7–226.2s |

Identical inputs produced identical task answers in all 20 sessions. They did not produce identical record-ID formatting or latency. This directly separates inference-level presentation variance from task-level correctness.

## 7. Operational findings near 900K

Tool-free retrieval and agentic code repair do not consume the context window in the same way.

The uncalibrated code artifact used 899K artifact tokens and produced roughly 917K–921K active input before the final repair work. For seed 103:

- the canary final turn exited without a response;
- two separately labeled repeats explicitly reported that Codex ran out of context-window room.

The calibrated code artifact used 879K artifact tokens:

- seed 104 produced 902,270 active input and passed hidden tests;
- seed 103 later timed out during loading turn 7 after 300 seconds, so it did not reach a repair result.

The evidence supports a practical headroom rule: do not size agentic tasks to the maximum active input that a tool-free lookup can tolerate. Reserve space for reasoning, tool calls, file diffs, and test output. The same-seed calibrated experiment is inconclusive because of its loading timeout.

## 8. Interpretation

The corrected evidence supports these narrow conclusions:

1. Codex CLI preserved genuine persisted histories through approximately 899K active input without compaction for the semantic task.
2. No large semantic-retrieval discontinuity appeared at 272K. Every tested length and depth cell was 10/10.
3. The v1 apparent 95%-depth weakness was an evaluator ambiguity and must not be attributed to the model.
4. Exact output formatting is substantially more variable than task correctness and should be reported separately.
5. Latency varies widely even on identical or shorter inputs.
6. Agentic code repair near the maximum window can fail from insufficient headroom even when tool-free tasks succeed.

The results do not establish that GPT-5.6 Sol is universally reliable at one million tokens, that all reasoning tasks are invariant with length, or that 272K is never an efficient operating point. They challenge only the proposition that useful semantic retrieval has a quality ceiling at 272K in this Codex configuration.

## 9. Limitations

- One model and one reasoning effort were tested.
- The primary statistical wave covers one semantic generator family.
- Ten paired scenarios per cell still yield a wide confidence interval.
- Synthetic archives are cleaner than repositories, logs, mixed media, and real conversations.
- Model aliases and server behavior can drift over time.
- Strict and substantive scoring are deterministic, but the substantive record-ID normalization is still a chosen rubric.
- The 899K code-headroom intervention lacks a successful same-seed calibrated result because that run timed out during loading.
- Cache state was observed but not experimentally controlled.

OpenAI's evaluation guidance recommends task-specific datasets, typical and adversarial cases, automated scoring calibrated with human judgment, and continuous expansion of the eval set. V2 follows that direction, but human-curated and production-derived cases remain future work.

## 10. Reproduction

Run local tests and the static self-test:

```bash
python3 -m unittest -v
python3 needle_haystack.py self-test
```

Plan a wave without model calls:

```bash
python3 needle_haystack.py run-wave \
  waves/paired-semantic-replication-v2.json \
  --output runs/paired-semantic-replication-v2 \
  --dry-run
```

Run or resume the frozen schedule:

```bash
python3 needle_haystack.py run-wave \
  waves/paired-semantic-replication-v2.json \
  --output runs/paired-semantic-replication-v2
```

Rescore saved text-task results after a rubric correction:

```bash
python3 needle_haystack.py rescore runs/paired-semantic-replication-v2
```

Build separate substantive and protocol heatmaps:

```bash
python3 needle_haystack.py visualize runs/paired-semantic-replication-v2 \
  --metric substantive --output substantive.html

python3 needle_haystack.py visualize runs/paired-semantic-replication-v2 \
  --metric strict --output protocol.html
```

Raw result JSON includes local session and rollout paths. Review and sanitize it before sharing.

## Published artifacts

- [Repo-native results](RESULTS.md)
- [Substantive heatmap](docs/screening-heatmap.html)
- [Strict protocol heatmap](docs/protocol-heatmap.html)
- [Machine-readable v2 summary](results/summary.json)
- [V1 invalidation note](results/V1_INVALIDATION.md)
- [Wave definitions](waves/)

## Sources

- OpenAI, [GPT-5.6 Sol model page](https://developers.openai.com/api/docs/models/gpt-5.6-sol).
- OpenAI, [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference).
- OpenAI, [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode).
- OpenAI, [evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices).
- Greg Kamradt, [Needle In A Haystack](https://github.com/gkamradt/needle-in-a-haystack).
