# Long-context evals for Codex

This repository contains the reproducible code, aggregate data, and visualizations for validity-first long-context evaluations of GPT-5.6 Sol in genuine persisted Codex CLI sessions.

The reasoning evaluation used five paired scenarios at 200K, 450K, and 899K active-context targets. Each scenario required either a 20-hop distributed chain or 20 ordered arithmetic state transitions. All 30 sessions completed without compaction or execution failure and passed substantively. Median final-turn latency increased from 12.1s to 14.5s for the chain and from 18.0s to 19.0s for the ledger; median end-to-end runtime rose from roughly 32–39s to 124s because the larger contexts required more loading turns.

The earlier semantic screening used ten paired scenarios at seven calibrated targets from 200K to 899K. All 70 sessions completed without compaction or execution failure, and substantive semantic accuracy was 350/350.

- View the [repo-native screening results](RESULTS.md).
- Read the [full report](REPORT.md).
- Open the [reasoning accuracy and latency report](docs/reasoning-accuracy-latency.html) or [semantic accuracy heatmap](docs/semantic-accuracy-heatmap.html) locally in a browser.
- Inspect the [reasoning summary](results/reasoning-summary.json), [semantic screening data](results/summary.json), and [catalog comparison](results/catalog-comparison.json).

The `/docs` folder also contains a GitHub Pages entry point. After this branch is merged, repository administrators can [publish it from the `main` branch's `/docs` folder](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site).

## What is included

`needle_haystack.py` uses Python's standard library to generate deterministic paired archives, reject ambiguous artifacts, load them through `codex exec` and `codex exec resume`, persist resumable randomized waves, inspect rollout metrics, and build uncertainty-aware HTML reports. It supports literal retrieval, semantic hard negatives, arbitrary-length distributed chains, ordered state ledgers, revision tracking, and code repair with hidden tests. It records context-loading time, final question-turn latency, and total runtime separately.

The repository intentionally excludes raw rollout files, session IDs, authentication data, generated model catalogs, and the 334 MB synthetic archive corpus. Those artifacts contain machine-local paths or version-coupled Codex data and are unnecessary to reproduce the experiment.

## Quick start

Requirements: a signed-in Codex CLI, Python 3.11 or newer, and enough account capacity for the context size you request.

```bash
python3 -m unittest -v
python3 needle_haystack.py self-test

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

python3 needle_haystack.py visualize runs \
  --output runs/results.html
```

Requested token counts size the synthetic artifact. The authoritative measurement is `actual_input_tokens` recorded from the persisted Codex rollout. A result is valid only if the run completes, reports zero compactions, and follows the task's tool policy.

Run or resume a predefined randomized wave:

```bash
python3 needle_haystack.py run-wave \
  waves/semantic-replication.json \
  --output runs/semantic-replication
```

The runner never silently retries failures. It writes an atomic `wave-status.json` and a decision log to `wave-events.jsonl` after every job.

Run the reasoning wave and build its report:

```bash
python3 needle_haystack.py run-wave \
  waves/reasoning-chain-v2.json \
  --output runs/reasoning-chain-v2

python3 needle_haystack.py reasoning-report \
  runs/reasoning-chain-v2 runs/reasoning-canary/ledger-*.result.json \
  runs/reasoning-replication/ledger-*.result.json \
  --output docs/reasoning-accuracy-latency.html \
  --summary results/reasoning-summary.json
```

## Scope

These are Codex CLI tests, not direct API tests. The results characterize this harness, model, configuration, and test date; they do not establish universal million-token reliability.

The length-by-depth design and heatmap presentation were inspired by Greg Kamradt's [Needle In A Haystack](https://github.com/gkamradt/needle-in-a-haystack). This implementation extends the basic retrieval pattern with evidence requirements, hard negatives, distributed reasoning, hidden-test code repair, and persisted Codex session validity checks.

## License

MIT. See [LICENSE](LICENSE).
