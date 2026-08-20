# Beyond 272K: evaluating Codex from 200K to 899K active context

**Publication date:** August 20, 2026<br>
**Model:** GPT-5.6 Sol, low reasoning effort<br>
**System under test:** genuine persisted Codex CLI sessions<br>
**Code and aggregate data:** [github.com/kumanday/long-context-evals](https://github.com/kumanday/long-context-evals)

## Executive summary

The reasoning evaluation used five paired seeds at 200K, 450K, and 899K for a 20-hop distributed chain and a 20-operation ordered state ledger.

- Sessions: **30/30 valid and uncompacted**
- Substantive task accuracy: **30/30**
- Chain final-turn medians: **12.1s, 13.1s, 14.5s**
- Ledger final-turn medians: **18.0s, 19.4s, 19.0s**
- Chain end-to-end medians: **31.9s, 54.7s, 124.1s**
- Ledger end-to-end medians: **39.2s, 63.0s, 123.7s**

The final reasoning turn slowed modestly as active context grew. Total runtime increased much more because 899K artifacts required nine loading turns instead of two at 200K.

The earlier semantic screening used ten paired scenarios at seven calibrated active-context targets: 200K, 260K, 272K, 300K, 450K, 700K, and 899K. Each session contained five unique semantic questions at 5%, 25%, 50%, 75%, and 95% depth.

- Sessions: **70/70 valid and uncompacted**
- Substantive task accuracy: **350/350**
- Every length-by-depth cell: **10/10**
- Wilson 95% interval for each `10/10` cell: **72.2–100%**
- Actual active input: **200,216–899,082 tokens**

The same semantic and revision artifacts were also repeated five times at 272K and 899K:

- Sessions: **20/20 valid and uncompacted**
- Substantive task accuracy: **60/60**
- Latency range: **44.4–226.2 seconds**, despite identical inputs within each cell

These results provide evidence against a large semantic-retrieval quality cliff at 272K in this harness. They do not establish perfect general long-context performance. Ten successes imply a wide 72.2–100% per-cell confidence interval, and the tasks remain synthetic.

The evaluation also found a practical operational boundary. Code-repair artifacts sized too close to the maximum window repeatedly exhausted the remaining context during agentic tool use. Task-specific calibration restored headroom for an independent 899K code case, which passed hidden tests at 902,270 active input tokens.

An initial 20-hop canary exposed a generator defect that produced empty node IDs after the eighth hop. Those chain results were discarded. A regression test now requires 20 unique nodes and a nonempty final value; all 15 chain sessions were regenerated and rerun after the fix.

## 1. Configuration and client limits

OpenAI documents GPT-5.6 Sol with a 1,050,000-token context window and 128,000 maximum output tokens. Its model page treats 272K as a pricing breakpoint: requests above 272K input are priced at higher multipliers. The public documentation does not describe 272K as a quality ceiling.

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

The harness raised the compaction threshold to 990,000 for evaluation turns. Every result records the runtime-reported model window, actual input, compaction count, and tool-policy validity. Configuration files alone are not accepted as evidence that a larger window took effect.

## 2. Evaluation design

### 2.1 Artifact validity oracle

Before a semantic artifact can be saved, the harness verifies:

- every question has a unique place/method/project signature;
- each signature has exactly one authoritative record;
- the oracle answer and evidence match the manifest;
- expected keys and evidence IDs are unique and appear exactly once;
- revision prompts contain the exact generated response key.

A static audit generated and checked 800 manifests across 100 seeds, four tasks, and two paired lengths. All passed.

### 2.2 Paired scenarios and filler

Within a seed, task facts, answers, controlled hard negatives, record IDs, and questions are identical across context lengths. Filler uses a deterministic `(seed, segment, slot)` identity. The shorter artifact's filler in each depth segment is an exact prefix of the longer artifact's filler.

This common-random-numbers design changes context length without changing the underlying scenario unpredictably.

### 2.3 Actual-context calibration

Wave columns represent desired active-context targets rather than raw artifact sizes. Each task has a separately calibrated artifact-size table.

| Desired active input | Semantic artifact | Chain artifact | Revision artifact | Code artifact |
|---:|---:|---:|---:|---:|
| 200K | 174K | 173K | 174K | 166K |
| 272K | 247K | 246K | 248K | 239K |
| 700K | 685K | 679K | 685K | 676K |
| 899K | 888K | 881K | 888K | 879K |

The 28-session calibration wave achieved:

- Mean absolute target error: **770 tokens**
- Maximum absolute target error: **3,270 tokens**
- Valid sessions: **28/28**
- Substantive items: **56/56**

Every result retains both the artifact target and the actual input reported by Codex.

### 2.4 Accuracy and failure categories

- **Substantive task accuracy:** correct answer and correct ordered evidence IDs after conservative record-ID normalization.

The substantive scorer accepts an optional `RECORD ` prefix and ignores record text after a correct ID. It does not reorder evidence, repair an incorrect answer, or infer a missing record.

Exact key and evidence-string conformance remains available as a diagnostic, but it is not treated as a long-context quality endpoint.

Compaction, timeouts, context exhaustion, nonzero CLI exits, malformed output, forbidden tool use, and task errors remain distinct states. Operational failures never enter the task-accuracy denominator.

### 2.5 Randomized, resumable execution

Wave definitions commit the seed list, repetitions, context targets, calibration table, and schedule seed before execution. The runner shuffles the complete Cartesian schedule deterministically, writes an atomic `wave-status.json` after every job, and appends decision events to `wave-events.jsonl`.

Existing failures are never silently rerun. A repeated attempt requires a separately labeled repetition or wave.

### 2.6 Genuine persisted Codex sessions

Every model call used `codex exec` to create a persisted session and `codex exec resume` to continue it. The harness loaded bounded context chunks, required exact load acknowledgements, then asked the scored question in the same session.

Semantic, chain, and revision tasks prohibited tools. Code tasks allowed workspace tools only during the final repair turn and were graded by hidden Python tests.

## 3. Experiments

| Experiment | Sessions | Purpose |
|---|---:|---|
| Static generator audit | 800 manifests | Reject ambiguity and broken pairing without model calls |
| Canary | 36 | Exercise all tasks at 200K, 272K, and uncalibrated 899K |
| Task calibration | 28 | Map artifact sizes to seven active-context targets |
| Primary semantic replication | 63 | Nine new paired seeds across all seven targets |
| Calibration semantic seed | 7 | Independent tenth seed for the primary semantic matrix |
| Focused repeatability | 20 | Five identical repetitions for semantic and revision at 272K/899K |
| Operational code probes | 3 uncalibrated + 2 calibrated | Characterize 899K code headroom and failure modes |
| Distributed reasoning | 30 | Test 20-hop traversal, ordered state transitions, and final-turn latency at 200K/450K/899K |

## 4. Distributed reasoning and speed

### 4.1 Task design

The distributed-chain task places 20 verified linkages from 2.5% to 97.5% depth. The model must start at a supplied node, follow all verified edges, return a 12-character final value, and list every evidence record in traversal order. Unverified edges use similar node names and rejected values.

The ordered-state-ledger task places 20 verified affine transformations at the same distributed depths. Physical document order differs from effective sequence order. Starting from a deterministic value, the model must apply every `state = (state * multiplier + increment) mod 10007` operation and return the final state with all evidence records in effective order.

Five paired seeds were run at 200K, 450K, and 899K. The same chain or ledger operations were preserved across context lengths; deterministic filler expanded the archive. All tasks prohibited tools.

### 4.2 Accuracy

| Task | 200K | 450K | 899K |
|---|---:|---:|---:|
| Distributed chain | 5/5 | 5/5 | 5/5 |
| Ordered state ledger | 5/5 | 5/5 | 5/5 |

Every session completed without compaction or execution error. A `5/5` cell has a Wilson 95% interval of 56.6–100%, so this remains a screening wave rather than a precise reliability estimate.

### 4.3 Final-turn latency and total runtime

| Task | Metric | 200K | 450K | 899K |
|---|---|---:|---:|---:|
| Chain | Final question turn | 12.1s | 13.1s | 14.5s |
| Chain | End to end | 31.9s | 54.7s | 124.1s |
| Ledger | Final question turn | 18.0s | 19.4s | 19.0s |
| Ledger | End to end | 39.2s | 63.0s | 123.7s |

For the chain, median final-turn latency rose 20.6% from 200K to 899K. For the ledger it rose 5.6%. The five-run ranges overlap: chain 899K final turns were 13.7–17.3s, while ledger 899K final turns were 18.2–21.5s.

End-to-end runtime increased by 3.9x for the chain and 3.2x for the ledger. That metric includes context loading, which grew from two persisted turns at 200K to nine at 899K. The final-turn metric is the closer measure of reasoning speed after context is active; total runtime is the user-visible cost of loading plus reasoning.

### 4.4 Generator validity correction

The first attempt to extend the existing chain generator to 20 hops reused slices from one SHA-256 digest. After eight nodes, the digest was exhausted and later nodes became empty or duplicated. The resulting chain runs were invalid and excluded from every reported aggregate.

The corrected generator hashes each node independently. A unit test now requires 20 unique starting nodes, 20 evidence records, and a nonempty 12-character final value. The 15-session chain wave was regenerated and rerun after this fix.

## 5. Primary semantic results

### 5.1 Length-by-depth matrix

Every primary cell was 10/10 substantively correct.

| Depth | 200K | 260K | 272K | 300K | 450K | 700K | 899K |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 5% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| 25% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| 50% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| 75% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| 95% | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |

The Wilson 95% confidence interval for each cell is 72.2–100%. Ten successes rule out a very poor success rate, but they do not precisely locate a rate near 100%.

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

### 5.3 Exact-string diagnostic

An exact-string diagnostic originally counted whether the response preserved the literal `RECORD ` prefix. Inspection showed that each session made one response-wide formatting choice: all five answers kept the prefix or all five omitted it. The apparent depth rows were therefore duplicates of one session-level formatting choice. This diagnostic was removed as a long-context endpoint and is not used in the reasoning wave.

## 6. Same-artifact repeatability

| Task | Target | Runs | Substantive | Time range |
|---|---:|---:|---:|---:|
| Semantic | 272K | 5 | 25/25 | 50.9–70.4s |
| Semantic | 899K | 5 | 25/25 | 124.1–180.5s |
| Revision | 272K | 5 | 5/5 | 44.4–61.3s |
| Revision | 899K | 5 | 5/5 | 137.7–226.2s |

Identical inputs produced identical task answers in all 20 sessions. They did not produce identical record-ID formatting or latency. This directly separates inference-level presentation variance from task-level correctness.

## 7. Operational findings near 900K

Tool-free retrieval and agentic code repair do not consume the context window in the same way.

An uncalibrated code artifact used 899K artifact tokens and produced roughly 917K–921K active input before final repair work. For seed 103:

- the canary final turn exited without a response;
- two separately labeled repeats explicitly reported that Codex ran out of context-window room.

A calibrated code artifact used 879K artifact tokens:

- seed 104 produced 902,270 active input and passed hidden tests;
- seed 103 later timed out during loading turn 7 after 300 seconds, so it did not reach a repair result.

The evidence supports a practical headroom rule: do not size agentic tasks to the maximum active input that a tool-free lookup can tolerate. Reserve space for reasoning, tool calls, file diffs, and test output. The same-seed calibrated experiment is inconclusive because of its loading timeout.

## 8. Interpretation

The evidence supports these narrow conclusions:

1. Codex CLI preserved genuine persisted histories through approximately 899K active input without compaction for the semantic task.
2. No large semantic-retrieval discontinuity appeared at 272K. Every tested length and depth cell was 10/10.
3. Both 20-record reasoning tasks passed at all three tested context sizes, but five sessions per cell leave wide confidence intervals.
4. Final reasoning-turn latency rose modestly; total runtime rose sharply because larger contexts required more loading turns.
5. Agentic code repair near the maximum window can fail from insufficient headroom even when tool-free tasks succeed.

The results do not establish that GPT-5.6 Sol is universally reliable at one million tokens, that all reasoning tasks are invariant with length, or that 272K is never an efficient operating point. They challenge only the proposition that useful semantic retrieval has a quality ceiling at 272K in this Codex configuration.

## 9. Limitations

- One model and one reasoning effort were tested.
- The primary statistical wave covers one semantic generator family.
- Ten paired scenarios per cell still yield a wide confidence interval.
- Synthetic archives are cleaner than repositories, logs, mixed media, and real conversations.
- Model aliases and server behavior can drift over time.
- Strict and substantive scoring are deterministic, but record-ID normalization is still a chosen rubric.
- The 899K code-headroom intervention lacks a successful same-seed calibrated result because that run timed out during loading.
- Cache state was observed but not experimentally controlled.
- The reasoning wave has five sessions per task and context cell; each 5/5 result has a 56.6–100% Wilson interval.
- Final-turn latency includes request transport and service variability, not model compute alone.

OpenAI's evaluation guidance recommends task-specific datasets, typical and adversarial cases, automated scoring calibrated with human judgment, and continuous expansion of the eval set. Human-curated and production-derived cases remain future work.

## 10. Reproduction

Run local tests and the static self-test:

```bash
python3 -m unittest -v
python3 needle_haystack.py self-test
```

Plan a wave without model calls:

```bash
python3 needle_haystack.py run-wave \
  waves/semantic-replication.json \
  --output runs/semantic-replication \
  --dry-run
```

Run or resume the frozen schedule:

```bash
python3 needle_haystack.py run-wave \
  waves/semantic-replication.json \
  --output runs/semantic-replication
```

Rescore saved text-task results after a rubric change:

```bash
python3 needle_haystack.py rescore runs/semantic-replication
```

Build the semantic heatmap and reasoning report:

```bash
python3 needle_haystack.py visualize runs/semantic-replication \
  --metric substantive --output semantic-accuracy.html

python3 needle_haystack.py reasoning-report \
  runs/reasoning-chain-v2 runs/reasoning-canary/ledger-*.result.json \
  runs/reasoning-replication/ledger-*.result.json \
  --output reasoning-accuracy-latency.html \
  --summary reasoning-summary.json
```

Raw result JSON includes local session and rollout paths. Review and sanitize it before sharing.

## Published artifacts

- [Repo-native results](RESULTS.md)
- [Reasoning accuracy and latency](docs/reasoning-accuracy-latency.html)
- [Reasoning summary](results/reasoning-summary.json)
- [Semantic accuracy heatmap](docs/semantic-accuracy-heatmap.html)
- [Machine-readable summary](results/summary.json)
- [Wave definitions](waves/)

## Sources

- OpenAI, [GPT-5.6 Sol model page](https://developers.openai.com/api/docs/models/gpt-5.6-sol).
- OpenAI, [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference).
- OpenAI, [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode).
- OpenAI, [evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices).
- Greg Kamradt, [Needle In A Haystack](https://github.com/gkamradt/needle-in-a-haystack).
