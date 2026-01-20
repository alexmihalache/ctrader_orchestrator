# Repository Sync Workflow: Private → Public

**Purpose**: Document the repeatable process for syncing changes from the private development repository to the public GitHub repository.

**Overview**: This workflow maintains two separate repositories:
- **Private**: `/Users/alexmihalache/ctrader_orchestrator` (full working repo with sensitive data)
- **Public**: `/Users/alexmihalache/ctrader_orchestrator_public` (sanitized for GitHub)

---

## Quick Reference

```bash
# One-command sync (after initial setup)
cd /Users/alexmihalache
./sync_to_public.sh
```

---

## Phase 1: Initial Setup (One-Time)

### 1.1 Create Public Repository Directory

```bash
mkdir -p /Users/alexmihalache/ctrader_orchestrator_public
```

### 1.2 Copy Exclusion List

Create a reference file for what to exclude:

```bash
cat > /Users/alexmihalache/sync_exclusions.txt << 'EOF'
.env
.env.*
tmp/agent/
.cursor/project/tmp/
artifacts/
research/workspaces/
__pycache__/
.venv/
venv/
*.pyc
.DS_Store
.git/
EOF
```

---

## Phase 2: Sync Content (Repeatable)

### 2.1 Copy Files with Exclusions

```bash
cd /Users/alexmihalache

rsync -av \
  --exclude='.env' \
  --exclude='.env.*' \
  --exclude='tmp/agent/' \
  --exclude='.cursor/project/tmp/' \
  --exclude='artifacts/' \
  --exclude='research/workspaces/' \
  --exclude='__pycache__/' \
  --exclude='.venv/' \
  --exclude='venv/' \
  --exclude='*.pyc' \
  --exclude='.DS_Store' \
  --exclude='.git/' \
  ctrader_orchestrator/ \
  ctrader_orchestrator_public/
```

**What gets copied**:
- All source code (`core/`, `research/`)
- `.cursor/` framework (rules, hooks, skills, commands)
- Configuration files (`.gitignore`, `pyproject.toml`, etc.)
- Documentation (`README.md`, `ARTICLE.md`, etc.)
- Example strategies and params (`research/shared/`)
- Experiments registry (`research/experiments/`)
- Methods registry (`research/methods/`)

**What gets excluded**:
- `.env` and credentials (sensitive)
- `tmp/agent/` (personal conversation logs - 258+ files with username)
- `artifacts/` (generated backtest outputs)
- `research/workspaces/` (22GB of real trading data)
- Python cache and virtual environments

### 2.2 Verify Copy Size

```bash
du -sh /Users/alexmihalache/ctrader_orchestrator_public

# Expected: ~10-15MB (vs 22GB+ in original)
```

---

## Phase 3: Sanitize Paths (Repeatable)

### 3.1 Replace Absolute Paths in Markdown Files

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public

# Replace specific repo paths with generic placeholder
find . -type f -name "*.md" -not -path "./.git/*" \
  -exec sed -i '' 's|/Users/alexmihalache/ctrader_orchestrator|<repo_root>|g' {} +

# Replace cAlgo paths with generic placeholder  
find . -type f -name "*.md" -not -path "./.git/*" \
  -exec sed -i '' 's|/Users/alexmihalache/cAlgo|<cAlgo_path>|g' {} +

# Replace any remaining personal paths
find . -type f -name "*.md" -not -path "./.git/*" \
  -exec sed -i '' 's|/Users/alexmihalache|<your_path>|g' {} +
```

### 3.2 Verify Path Sanitization

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public

# Should return 0 or only acceptable instances
grep -r "/Users/alexmihalache" --include="*.md" --exclude-dir=.git | wc -l

# Review any remaining instances
grep -r "/Users/alexmihalache" --include="*.md" --exclude-dir=.git | head -20
```

---

## Phase 4: Remove Private Strategies (As Needed)

### 4.1 Remove Strategy Directories

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public/research/shared/strategies

# Remove specific strategies (adjust list as needed)
rm -rf xev_probe_v1 tickbot_composite_v1
```

### 4.2 Update Strategy Registry

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public/research/shared/strategies

# Manual edit recommended: Remove entries from STRATEGIES.yml
# Or use awk to filter out specific strategies
```

### 4.3 Remove Related Example Files

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public/research/shared/examples

# Remove all files related to deleted strategies
rm -rf tickbot_composite_v1_*
rm -rf xev_probe_v1_*
```

---

## Phase 5: Clean Catalog and Workspaces

### 5.1 Remove Generated Catalog Files

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public/research/catalog

# Remove rebuildable files
rm -f INDEX.jsonl exports/*.json
```

### 5.2 Ensure Clean Default Workspace Exists

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public/research

# Workspace should already exist from sync, just verify
ls -la workspaces/research_1/
```

---

## Phase 6: Regenerate Rebuildable Files

### 6.1 Rebuild Catalog Index

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public/research/catalog

python3 rebuild_catalog.py
```

### 6.2 Rebuild Methods Scorecard

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public/research/methods

python3 build_scorecard.py
```

---

## Phase 7: Security Verification

### 7.1 Verify No Credentials

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public

# Search for potential credentials
grep -rE "(CTID|AUTH_TOKEN|api.?key|password|secret)" \
  --include="*.{py,md,json,yml}" \
  --exclude-dir=.git \
  | grep -v "example" \
  | grep -v "your_" \
  | grep -v "placeholder"

# Should return empty or only template/example references
```

### 7.2 Verify Sensitive Files Excluded

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public

# These should NOT exist
test -f .env && echo "ERROR: .env exists" || echo "✓ .env not found"
test -d tmp/agent && echo "ERROR: tmp/agent exists" || echo "✓ tmp/agent not found"
```

### 7.3 Verify Original Unchanged

```bash
cd /Users/alexmihalache/ctrader_orchestrator

# These SHOULD still exist in original
test -f .env && echo "✓ Original: .env exists" || echo "ERROR: .env missing"
test -d tmp/agent && echo "✓ Original: tmp/agent exists" || echo "ERROR: tmp/agent missing"
du -sh research/workspaces/ # Should still show ~22GB
```

---

## Phase 8: Git Operations

### 8.1 Review Changes

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public

git status --short | head -50
git diff --stat
```

### 8.2 Stage and Commit Changes

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public

git add -A

git commit -m "Update: [describe changes]

- [List major changes]
- [File additions/removals]
- [Documentation updates]

All personal paths sanitized to generic placeholders."
```

### 8.3 Verify Clean State

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public

git status
git log --oneline -5
```

---

## Pre-Push Checklist

```bash
cd /Users/alexmihalache/ctrader_orchestrator_public

echo "=== Pre-Push Checklist ==="

# 1. Size check
echo "Repository size:"
du -sh .

# 2. No credentials
test -f .env && echo "  ✗ FAIL: .env exists" || echo "  ✓ PASS: no .env"

# 3. No large files
find . -type f -size +10M -not -path "./.git/*" | head -10

# 4. No absolute paths in main docs
grep "/Users/alexmihalache" README.md documentation/ARTICLE.md 2>/dev/null || echo "  ✓ PASS"

# 5. Git status
git status --short

# 6. Recent commits
git log --oneline -3
```

---

**Last Updated**: 2026-01-20
