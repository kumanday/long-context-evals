# Beyond 272K: testing GPT-5.6 Sol through 900K tokens in Codex CLI

**Publication date:** August 18, 2026<br>
**Experiment dates:** August 16–18, 2026<br>
**Code and aggregate data:** [github.com/kumanday/long-context-evals](https://github.com/kumanday/long-context-evals)

## Executive summary

OpenAI documents GPT-5.6 Sol with a 1,050,000-token context window. The same model page says requests above 272K input tokens receive higher pricing. Those are separate facts: 1.05M is the advertised model window, while 272K is a pricing breakpoint in the current public documentation—not a published quality limit.

Codex introduced another layer. Our remotely refreshed local model catalog advertised a 272,000-token default context, an 872,000-token maximum, and a 95% effective-context factor. A `model_context_window = 1_050_000` line in `config.toml` was therefore insufficient on its own. A separate local model catalog with both `context_window` and `max_context_window` set to 1,050,000 made Codex report 997,500 usable tokens, which is 95% of the advertised window.

We then tested the configured client through genuine persisted Codex CLI sessions. The main screening wave comprised 84 independent sessions: seven requested context lengths, four task families, and three deterministic seeds, all using GPT-5.6 Sol at low reasoning effort. Actual final-turn input ranged from 222,041 to 909,575 tokens.

The result was 164/168 substantive task items correct (97.6%). Every session completed, every session was uncompacted, and every run followed its tool policy. Five-hop reasoning and hidden-test code repair were perfect across all lengths. The four substantive failures were semantic hard-negative errors at 95% context depth. At the 272K target row, substantive accuracy was 24/24; at the 899K target row, it was also 24/24.

This is evidence against treating 272K as a general quality boundary for this model and harness. It is not evidence that every workload is equally reliable near one million tokens. The suite used one model, one reasoning effort, three seeds, and four synthetic task templates. It also found a concrete end-of-context weakness and a substantial latency increase.

## 1. The question we tested

The project began with a practical discrepancy:

1. OpenAI's [model catalog](https://developers.openai.com/api/docs/models) advertised 1.05M context for GPT-5.6 Sol, Terra, and Luna.
2. Codex initially reported only 258,400 usable tokens, even when `config.toml` requested 1,050,000.
3. The effective model catalog contained lower `context_window` and `max_context_window` values.

That produced two separate research questions:

- **Client question:** Which Codex configuration layer actually controls the usable context window?
- **Model-behavior question:** Once Codex genuinely carries more than 272K tokens without compaction, does retrieval or reasoning quality show a discontinuity around 272K?

This report covers Codex CLI and its persisted session mechanism. It does not present direct API tests. That distinction matters because the objective was to evaluate the product path whose context meter, catalog, compaction behavior, and persisted rollouts users actually encounter in Codex.

## 2. Configuration and the catalog ceiling

### 2.1 Three limits were involved

The effective window was controlled by three related values:

- The model's advertised service capacity.
- The selected Codex model catalog entry.
- Codex's automatic compaction threshold.

The [GPT-5.6 Sol model page](https://developers.openai.com/api/docs/models/gpt-5.6-sol) lists a 1,050,000-token context window and 128,000 maximum output tokens. It also states that prompts above 272K input tokens are priced at 2× input and 1.5× output for the full request.

The [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference) documents all three client settings used here:

- `model_context_window`: context tokens available to the active model.
- `model_auto_compact_token_limit`: the threshold that triggers automatic history compaction.
- `model_catalog_json`: a path to a JSON model catalog loaded at startup.

The catalog entries also carried `effective_context_window_percent = 95`. Therefore:

```text
1,050,000 × 0.95 = 997,500 usable tokens
  872,000 × 0.95 = 828,400 usable tokens
  272,000 × 0.95 = 258,400 usable tokens
```

### 2.2 Observed catalog state

On the publication date, the relevant local diagnostics showed:

| Catalog source | `context_window` | `max_context_window` | Effective percent | Implied usable window |
|---|---:|---:|---:|---:|
| Remotely refreshed cache | 272,000 | 872,000 | 95% | 258,400 default; 828,400 at the cached maximum |
| Local evaluation override | 1,050,000 | 1,050,000 | 95% | 997,500 |

All three GPT-5.6 entries—Sol, Terra, and Luna—had the same window fields in these two catalog snapshots. Only Sol was used for the quality screening.

For comparison, `codex debug models --bundled` in standalone Codex CLI 0.144.3 showed 372,000 for both bundled fields. That value was not the window reported by the no-user-config execution. In other words, `--ignore-user-config` should not be described as “force the bundled catalog”: it removes the user's configuration, but the execution can still use refreshed model metadata. The public runner uses the more accurate label `no-user-config`.

### 2.3 Working configuration

The interactive configuration was:

```toml
model = "gpt-5.6-sol"
model_context_window = 1_050_000
model_auto_compact_token_limit = 900_000
model_catalog_json = "/absolute/path/to/models-1m.json"
```

The evaluation runner explicitly raised the compaction threshold to 990,000 for each `codex exec` turn so the experiment could approach the 997,500-token effective window. That override was specific to the benchmark. A 900,000 threshold left more safety margin for ordinary interactive work.

The catalog was generated from the target CLI's bundled catalog, then only the two context fields were changed for the three GPT-5.6 slugs:

```bash
codex debug models --bundled \
  | jq '(.models[]
      | select(.slug | test("^gpt-5\\.6-(sol|terra|luna)$"))
      | .context_window) = 1050000
    | (.models[]
      | select(.slug | test("^gpt-5\\.6-(sol|terra|luna)$"))
      | .max_context_window) = 1050000' \
  > "$PWD/models-1m.json"
```

The generated file is intentionally not committed. Model catalog schemas are client-version-dependent and include more than context limits, so a catalog should be regenerated from the exact Codex binary that will consume it. A local override also does not grant service access by itself; effective behavior must be verified in a fresh session.

### 2.4 Evidence that both client and service behavior changed

Before the full wave, four literal-retrieval probes isolated the configuration ceiling:

| Configuration | Target | Reported usable window | Final reported active input | Compactions | Valid long-context run? |
|---|---:|---:|---:|---:|---|
| No user config; remote default | 400K | 258,400 | 177,274 | 2 | No |
| No user config; scalar window 872K | 700K | 828,400 | 739,423 | 0 | Yes |
| No user config; scalar window 872K | 800K | 828,400 | 83,146 after compaction | 2 | No |
| Custom 1.05M catalog | 899K | 997,500 | 901,875 | 0 | Yes |

The 700K run completed with 739,423 active input tokens and no compaction, so the service path accepted substantially more than 272K without the custom catalog once the client was allowed to use the remotely advertised 872K maximum. The compacted 800K probe shows that the 828,400 effective client ceiling still mattered. The uncompacted 899K run shows that the service accepted the larger request when the local catalog advertised the full 1.05M model window.

Literal answers recovered after compaction were not counted as valid long-context evidence. Once compaction occurs, the model no longer has the original full history, regardless of whether a summary happens to preserve the requested facts.

## 3. Experimental method

### 3.1 Genuine persisted Codex sessions

The harness uses the workflow documented in [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode): `codex exec` starts a persisted session, JSONL output exposes the session identifier and token usage, and `codex exec resume <SESSION_ID>` continues the same session.

For each independent run, the harness:

1. Deterministically generated a coherent synthetic archive and private answer manifest.
2. Split the archive on paragraph boundaries into chunks no larger than 500,000 characters.
3. Sent the first chunk through `codex exec` and every later chunk through `codex exec resume` in the same session.
4. Required an exact `LOADED n/N` acknowledgement during loading.
5. Sent the retrieval, reasoning, or repair task only after the archive was loaded.
6. Parsed Codex's JSONL events and persisted rollout to record actual input usage, reported model window, compaction events, tool events, duration, and output.
7. Scored the final response against the hidden manifest or hidden Python tests.

The archive was therefore model-visible conversation history carried through Codex's normal persistence mechanism. It was not searched externally or injected into a synthetic scorer. Semantic, chain, and revision tasks prohibited tools throughout. Code tasks prohibited tools during loading and allowed normal workspace inspection and editing only on the final repair turn.

### 3.2 Validity rules

A run contributed to quality results only when all of the following held:

- The final Codex turn completed successfully.
- The persisted rollout reported zero compactions.
- Loading turns used no tools.
- The final turn followed the task-specific tool policy.
- Codex reported actual input and context-window token counts.
- Evidence requirements or hidden tests were satisfied by the scorer.

Timeouts, context rejection, malformed output, compaction, forbidden tool use, missing evidence, and wrong answers remained distinct outcomes. None of the 84 screening sessions fell into an invalid category.

Requested context length was a generation target based on 4.72 characters per token. It was not treated as the authoritative measurement. Final-turn `actual_input_tokens` from Codex included the generated archive plus conversation and harness overhead, so observed inputs could be higher or slightly lower than the requested artifact size.

### 3.3 Task families

The original needle-in-a-haystack method popularized a useful two-dimensional view: vary both context length and needle position. Greg Kamradt's [Needle In A Haystack](https://github.com/gkamradt/needle-in-a-haystack) and its [visualization notebook](https://github.com/gkamradt/needle-in-a-haystack/blob/main/viz/CreateVizFromLLMTesting.ipynb) informed that structure. This suite kept the length-by-depth grid but made the tasks harder and added Codex-specific validity checks.

| Task | Construction | Passing contract |
|---|---|---|
| Semantic hard negatives | Five authoritative facts at 5%, 25%, 50%, 75%, and 95%, each surrounded by near-duplicate records; questions paraphrased the source | Exact person plus the authoritative record for all queried clues |
| Five-hop chain | Five verified links distributed across the same five depths, with unverified near-match links | Final value plus every verified record in traversal order |
| Revision tracking | Five out-of-document-order SET and REVOKE records distributed across context | Final active status plus all five authoritative records in effective order |
| Code repair | Four authoritative allocator requirements plus a superseded rule, distributed across context; the workspace began with the superseded implementation | Patched `allocator.py` passed hidden deterministic tests |

Semantic sessions produced five separately scored items. Each chain, revision, and code session produced one. Across 21 sessions per task family, the wave therefore contained 168 scored items: 105 semantic, 21 chain, 21 revision, and 21 code.

### 3.4 Matrix and environment

```text
Requested lengths: 200K, 260K, 272K, 300K, 450K, 700K, 899K
Tasks:             semantic, chain, revision, code
Seeds:             1, 2, 3
Sessions:          7 × 4 × 3 = 84
Model:             gpt-5.6-sol
Reasoning effort:  low
Effective window:  997,500
Compaction limit:  990,000
```

The screening used standalone `codex-cli 0.144.3` on macOS. The Codex desktop bundle present during verification was `0.148.0-alpha.9`. The harness used Python 3.14.3 and only the standard library; `jq` was used for catalog inspection and transformation, not scoring.

## 4. Results

### 4.1 Overall validity and accuracy

- Sessions completed: **84/84**
- Valid uncompacted sessions: **84/84**
- Compacted sessions: **0**
- Execution failures: **0**
- Strict accuracy: **157/168 (93.5%)**
- Substantive accuracy: **164/168 (97.6%)**
- Largest final-turn input: **909,575 tokens**

Strict scoring required the exact response key, answer, and evidence structure. Substantive scoring required the correct answer and complete evidence even when a response used the schema placeholder `POLICY` instead of copying the generated policy identifier into the key field. The distinction affected revision responses only.

### 4.2 Accuracy by task

| Task | Strict | Substantive | Interpretation |
|---|---:|---:|---|
| Semantic | 101/105 (96.2%) | 101/105 (96.2%) | Four genuine wrong-record selections |
| Five-hop chain | 21/21 (100%) | 21/21 (100%) | Every final value and complete path correct |
| Revision | 14/21 (66.7%) | 21/21 (100%) | Seven exact-key protocol failures; status and full audit trail correct |
| Code repair | 21/21 (100%) | 21/21 (100%) | Every patched file passed hidden tests |
| **Total** | **157/168 (93.5%)** | **164/168 (97.6%)** | All runs valid and uncompacted |

The revision discrepancy is a useful evaluation lesson. The original prompt showed a literal placeholder in its JSON example. Seven responses copied that placeholder into the key while returning the correct generated status and all five correct evidence records. The public generator now interpolates the required exact key into the example. Historical results remain reported under both contracts rather than silently rescored.

### 4.3 Accuracy and latency by requested length

Each length row contains 12 sessions and 24 scored items.

| Target | Actual final-turn input range | Strict | Substantive | Mean session time |
|---:|---:|---:|---:|---:|
| 200K | 222,041–229,086 | 23/24 | 24/24 | 40.6s |
| 260K | 280,320–287,210 | 22/24 | 23/24 | 54.5s |
| 272K | 291,776–300,598 | 23/24 | 24/24 | 46.1s |
| 300K | 318,353–327,955 | 22/24 | 23/24 | 44.7s |
| 450K | 463,427–475,208 | 22/24 | 23/24 | 63.8s |
| 700K | 703,488–714,790 | 23/24 | 23/24 | 92.3s |
| 899K | 892,049–909,575 | 22/24 | 24/24 | 116.4s |

There was no monotonic quality decline with length and no discontinuity around 272K. The 899K row achieved perfect substantive accuracy. Latency, however, rose materially: mean session time was 40.6 seconds at the 200K target and 116.4 seconds at 899K. The data therefore challenge a 272K quality boundary, not a claim that shorter contexts are faster or cheaper.

### 4.4 Position effects

Semantic retrieval isolated depth because each session asked about five independent authoritative records.

| Semantic depth | Correct |
|---:|---:|
| 5% | 21/21 (100%) |
| 25% | 21/21 (100%) |
| 50% | 21/21 (100%) |
| 75% | 21/21 (100%) |
| 95% | 17/21 (81.0%) |

All four substantive failures occurred at 95% depth. In each case, the response selected an earlier hard-negative record instead of the later authoritative near-match. The failure cells appeared at 260K, 300K, 450K, and 700K; all three 899K semantic sessions were fully correct. This pattern points to end-of-context semantic discrimination rather than a general post-272K collapse.

The [repo-native results view](RESULTS.md) renders directly on GitHub. The [HTML heatmap](docs/screening-heatmap.html) provides compact color encoding and token-count tooltips, while [summary.json](results/summary.json) contains the machine-readable strict and substantive aggregates.

## 5. Findings

### 5.1 The Codex catalog was a real client-side constraint

Setting `model_context_window` alone did not produce the requested 1.05M window when the effective catalog advertised a lower maximum. `codex debug models`, the refreshed cache, and fresh runtime token reports were all necessary to distinguish requested configuration from effective behavior.

The safe diagnostic sequence is:

```bash
codex debug models \
  | jq '.models[]
      | select(.slug | test("^gpt-5\\.6-(sol|terra|luna)$"))
      | {slug, context_window, max_context_window, effective_context_window_percent}'
```

Then verify the `model_context_window` reported by a new persisted session. Editing `models_cache.json` is not durable because that cache is refreshed. The documented `model_catalog_json` path provides a separate startup catalog.

### 5.2 A server-side capability increase was necessary but not sufficient

The valid 700K no-user-config run demonstrates that the service path had begun accepting requests well beyond the 272K default. The custom catalog was still required to move the client from the remote maximum's 828,400 effective tokens to 997,500. The most defensible conclusion is therefore “both”: service behavior supported the larger requests, while the local catalog still determined whether Codex preserved that history instead of compacting it.

### 5.3 We found no evidence that 272K was a quality cliff

The comparison immediately around the breakpoint was deliberately fine-grained: 260K, 272K, and 300K requested artifacts produced roughly 280K–328K actual inputs. Substantive results were 23/24, 24/24, and 23/24 respectively. The 272K row was not uniquely strong, and the 300K row did not collapse.

The strongest evidence came from tasks that demanded more than literal lookup. Five distributed hops and hidden-test code repair remained perfect through roughly 902K and 910K actual input, respectively. Revision reasoning was substantively perfect at every length.

### 5.4 The weakness was positional and semantic

The only genuine errors combined two stressors: paraphrased clues among near-duplicates and an authoritative record at 95% depth. Literal retrieval, distributed chains, and code repair did not expose the same weakness. A follow-up should therefore add more semantic templates and many more seeds at the end of context rather than merely repeating easy exact-string needles.

### 5.5 Protocol accuracy and task accuracy must be reported separately

A single strict score would make revision tracking look like a 66.7% task. Inspection showed that the model had the correct status and full ordered evidence in every revision session; the failures were confined to the response key. Reporting both strict and substantive accuracy preserves the protocol issue without misclassifying it as reasoning failure.

## 6. What this report does not establish

The evidence has important limits:

- Only GPT-5.6 Sol was screened; Terra and Luna were configured but not evaluated.
- Only low reasoning effort was used.
- Three seeds per cell are enough for screening, not precise confidence intervals.
- Each task family uses one deterministic generator template.
- Synthetic coherent archives are cleaner than real repositories, chats, logs, or mixed-media histories.
- Persisted multi-turn loading may behave differently from a single monolithic request.
- The code-repair task covers one allocator implementation and one hidden-test family.
- No direct API cost or latency comparison was performed.
- Model behavior and remote catalog entries can change after the publication date.

The current public model documentation does not describe 272K as a quality ceiling. It describes 1.05M as the model window and 272K as the point above which pricing changes. This report evaluates observed quality around and beyond that breakpoint; it cannot validate or refute unpublished internal tuning claims.

## 7. Reproduction

### 7.1 Verify the harness locally

```bash
git clone https://github.com/kumanday/long-context-evals.git
cd long-context-evals
python3 -m unittest -v
python3 needle_haystack.py self-test
```

### 7.2 Inspect and configure Codex

First inspect effective entries with `codex debug models`. If a local catalog is needed, generate it from the target binary using the command in section 2.3, then copy the relevant keys from [config.example.toml](config.example.toml) into `~/.codex/config.toml`.

Restart Codex after changing the startup catalog and verify both the effective catalog and the window reported by a fresh run. Configuration inspection without runtime verification is insufficient.

### 7.3 Run one challenge

```bash
mkdir -p runs

python3 needle_haystack.py generate \
  --task semantic \
  --tokens 272000 \
  --chars-per-token 4.72 \
  --depths 5%,25%,50%,75%,95% \
  --seed 1 \
  --output runs/semantic-272000-s1.txt

python3 needle_haystack.py run-cli \
  runs/semantic-272000-s1.manifest.json \
  --model gpt-5.6-sol \
  --effort low
```

The run command writes the final response and a result JSON beside the manifest. Result JSON includes local session and rollout paths; review it before sharing.

### 7.4 Recreate the screening matrix

The following loop schedules the same 84 cells sequentially. It can take hours and consume substantial account capacity.

```bash
mkdir -p runs/screening

for tokens in 200000 260000 272000 300000 450000 700000 899000; do
  for task in semantic chain revision code; do
    for seed in 1 2 3; do
      base="runs/screening/${task}-${tokens}-s${seed}"
      python3 needle_haystack.py generate \
        --task "$task" \
        --tokens "$tokens" \
        --chars-per-token 4.72 \
        --depths 5%,25%,50%,75%,95% \
        --seed "$seed" \
        --output "${base}.txt" &&
      python3 needle_haystack.py run-cli \
        "${base}.manifest.json" \
        --model gpt-5.6-sol \
        --effort low
    done
  done
done

python3 needle_haystack.py visualize runs/screening \
  --output runs/screening/results.html
```

Do not merge compacted cells into the retrieval denominator. A compacted run is evidence about the client ceiling, not evidence that the original long context remained available.

## 8. Recommended next phase

The screening wave supports a narrower, higher-power follow-up:

1. Run at least 20 seeds for semantic hard negatives at 95% depth across 260K, 272K, 300K, 700K, and 899K.
2. Add multiple semantic domains, relation types, and adversarial near-match layouts.
3. Add repository-shaped code tasks with requirements, tests, and superseded decisions spread across files and turns.
4. Compare low, medium, and high effort on matched cells only after task diversity increases.
5. Separate cold and repeated prompts to quantify cache effects on latency.
6. Repeat the catalog-ceiling probes after each Codex release because bundled and remotely refreshed entries can change independently.

## 9. Published artifacts and provenance

This repository publishes:

- The complete standard-library generator, runner, scorer, and visualizer.
- Unit tests and a local self-test.
- The 84-session wave definition.
- Machine-readable aggregate screening results.
- A sanitized catalog-ceiling comparison.
- A standalone HTML heatmap.

The raw 334 MB generated corpus, 84 response/result pairs, Codex session identifiers, local rollout paths, authentication files, and generated model catalog are retained outside the public repository. The aggregate data preserve the measurements required for every table in this report without exposing local machine state.

## Sources

- OpenAI, [GPT-5.6 Sol model page](https://developers.openai.com/api/docs/models/gpt-5.6-sol).
- OpenAI, [model catalog](https://developers.openai.com/api/docs/models).
- OpenAI, [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference).
- OpenAI, [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode).
- Greg Kamradt, [Needle In A Haystack](https://github.com/gkamradt/needle-in-a-haystack).
- Greg Kamradt, [CreateVizFromLLMTesting.ipynb](https://github.com/gkamradt/needle-in-a-haystack/blob/main/viz/CreateVizFromLLMTesting.ipynb).
