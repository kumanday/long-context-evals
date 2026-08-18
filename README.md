# Long-context evals for Codex

This repository contains the reproducible code, aggregate data, and visualizations behind an 84-session evaluation of GPT-5.6 Sol in genuine persisted Codex CLI sessions from roughly 222K to 910K actual input tokens.

The headline result: all 84 sessions completed without compaction or execution failure. Substantive accuracy was 164/168 (97.6%), with no observed quality discontinuity at 272K. The four substantive errors were semantic hard-negative mistakes at 95% context depth.

- View the [repo-native screening results](RESULTS.md).
- Read the [full report](REPORT.md).
- Open the [interactive screening heatmap](docs/screening-heatmap.html) locally in a browser.
- Inspect the [aggregate screening data](results/summary.json) and [catalog comparison](results/catalog-comparison.json).

The `/docs` folder also contains a GitHub Pages entry point. After this branch is merged, repository administrators can [publish it from the `main` branch's `/docs` folder](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site).

## What is included

`needle_haystack.py` uses Python's standard library to generate deterministic archives, load them through `codex exec` and `codex exec resume`, score responses, inspect persisted rollout metrics, and build an HTML length-by-depth heatmap. It supports literal retrieval, semantic hard negatives, five-hop chains, revision tracking, and code repair with hidden tests.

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

## Scope

These are Codex CLI tests, not direct API tests. The results characterize this harness, model, configuration, and test date; they do not establish universal million-token reliability.

The length-by-depth design and heatmap presentation were inspired by Greg Kamradt's [Needle In A Haystack](https://github.com/gkamradt/needle-in-a-haystack). This implementation extends the basic retrieval pattern with evidence requirements, hard negatives, distributed reasoning, hidden-test code repair, and persisted Codex session validity checks.

## License

MIT. See [LICENSE](LICENSE).
