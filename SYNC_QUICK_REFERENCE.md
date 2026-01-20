# Sync Quick Reference Card

Fast reference for syncing private → public repository.

## One-Command Sync

```bash
/Users/alexmihalache/sync_to_public.sh
```

Then review, commit, and push.

## Manual Sync (3 Steps)

### 1. Sync Files

```bash
cd /Users/alexmihalache
rsync -av \
  --exclude='.env' --exclude='.env.*' --exclude='tmp/agent/' \
  --exclude='.cursor/project/tmp/' --exclude='artifacts/' \
  --exclude='research/workspaces/' --exclude='__pycache__/' \
  --exclude='.venv/' --exclude='venv/' --exclude='*.pyc' \
  --exclude='.DS_Store' --exclude='.git/' \
  ctrader_orchestrator/ ctrader_orchestrator_public/
```

### 2. Sanitize Paths

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public
find . -type f -name "*.md" -not -path "./.git/*" \
  -exec sed -i '' 's|/Users/alexmihalache/ctrader_orchestrator|<repo_root>|g' {} +
find . -type f -name "*.md" -not -path "./.git/*" \
  -exec sed -i '' 's|/Users/alexmihalache/cAlgo|<cAlgo_path>|g' {} +
find . -type f -name "*.md" -not -path "./.git/*" \
  -exec sed -i '' 's|/Users/alexmihalache|<your_path>|g' {} +
```

### 3. Regenerate Files

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public
python3 research/catalog/rebuild_catalog.py
python3 research/methods/build_scorecard.py
```

## Pre-Push Checks

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public

# Size (should be <20MB)
du -sh .

# No credentials
test -f .env && echo "FAIL" || echo "PASS"

# Review changes
git status
git diff --stat

# Commit
git add -A
git commit -m "Update: [description]"
```

## After Removing Strategies

If you removed strategies from private repo:

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public

# Remove from strategies
cd research/shared/strategies
rm -rf <strategy_name>

# Remove from examples
cd ../examples
rm -rf <strategy_name>_*

# Update STRATEGIES.yml manually
```

## Full Documentation

See [SYNC_WORKFLOW.md](SYNC_WORKFLOW.md) for complete process.
