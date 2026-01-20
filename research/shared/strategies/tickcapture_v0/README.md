# tickcapture_v0

Legacy tick logger that writes a simple text format (per-tick lines).

## Notes
- This is primarily kept for historical reference and compatibility.
- The `tickcapture` plugin can ingest `.txt` (and `.txt.gz`) outputs, but `tickcapture_v1` is preferred for performance and disk size.

## How to run

```bash
ARTIFACTS_ROOT="$PWD/research/workspaces/research_1/artifacts"

uv run python run_cli.py strategy-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id tickcapture_v0 \
  --source-dir research/shared/strategies/tickcapture_v0/tickcapture_v0 \
  --plugin-id tickcapture

uv run python run_cli.py build-dotnet \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id tickcapture_v0 \
  --csproj research/shared/strategies/tickcapture_v0/tickcapture_v0/tickcapture_v0.csproj \
  --configuration Release \
  --tfm net6.0 \
  --output-name tickcapture_v0.algo
```

Example params/scenarios:
- `research/shared/examples/tickcapture_params.json`
- `research/shared/examples/tickcapture_scenario.json`

