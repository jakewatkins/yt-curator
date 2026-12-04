#!/bin/bash
# Deploy yt-curator to ~/apps/yt-curator.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DEPLOY_DIR="$HOME/apps/yt-curator"
DEV_STATE_DIR="$HOME/.local/state/yt-curator"   # where dev runs kept state

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"; }

log "Starting yt-curator deploy..."

log "Running tests..."
(cd "$SCRIPT_DIR" && uv run --quiet pytest -q)

mkdir -p "$DEPLOY_DIR/logs" "$DEPLOY_DIR/state"

# Fresh venv on a uv-managed Python, so OS or Homebrew Python upgrades can't break it.
log "Building venv..."
rm -rf "$DEPLOY_DIR/venv"
uv venv --quiet --managed-python --python 3.12 "$DEPLOY_DIR/venv"
uv pip install --quiet --python "$DEPLOY_DIR/venv/bin/python" "$SCRIPT_DIR"

log "Installing launcher and config..."
cp "$SCRIPT_DIR/deploy/yt-curator" "$DEPLOY_DIR/yt-curator"
chmod +x "$DEPLOY_DIR/yt-curator"
cp "$SCRIPT_DIR/deploy/config.toml" "$DEPLOY_DIR/config.toml"

# One-time carry-over of state from dev runs; never overwrites deployed state.
for f in state.json removed.jsonl; do
    if [ ! -e "$DEPLOY_DIR/state/$f" ] && [ -e "$DEV_STATE_DIR/$f" ]; then
        cp "$DEV_STATE_DIR/$f" "$DEPLOY_DIR/state/$f"
        log "Migrated $f from $DEV_STATE_DIR"
    fi
done

"$DEPLOY_DIR/yt-curator" --help > /dev/null
log "Deploy complete: $DEPLOY_DIR (Digital Valet runs it after okf-indexer)."
