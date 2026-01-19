# Methods registry (repo-wide)

This directory implements the **self-updating methods system** from the quant research loop spec:

- `METHODS.yml`: human-edited catalog (method cards, lifecycle state, failure modes).
- `USAGE_LOG.ndjson`: append-only usage records (evidence links + outcomes).
- `METHOD_SCORECARD.csv`: generated rollup from usage log.

## Ground rules

- `USAGE_LOG.ndjson` is append-only.
- `METHODS.yml` can evolve, but changes should be attributable to evidence (link to experiments/results).
- New methods start as `experimental` by default.
- Promotion/demotion should be driven by observed invalid rates, robustness pass rates, and net delta vs baseline in *your* environment.

