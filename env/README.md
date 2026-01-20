# env/ (templates only)

This folder holds **non-secret templates** and conventions for running the orchestrator.

Rules:
- Do **not** commit real credentials.
- Use `.env` in the repo root for local runs (ignored by git).
- Use profiled variables when you have multiple cTrader accounts:
  - `CTRADER_<PROFILE>_CTID`
  - `CTRADER_<PROFILE>_ACCOUNT`
  - `CTRADER_<PROFILE>_AUTH_TOKEN`

See:
- `env/examples/env_credentials_only.example` (template)

