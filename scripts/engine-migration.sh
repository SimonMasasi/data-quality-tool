#!/usr/bin/env bash
# Autogenerate a migration for the engine's local SQLite store.
#   ./scripts/engine-migration.sh "add analysis jobs"
# Builds a scratch DB at the current head, then diffs it against the models.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT
cd "$ROOT"
uv run --package dq-engine python - "$SCRATCH/scratch.db" "$1" <<'PY'
import sys
from alembic import command
from alembic.config import Config
from engine.core.db import MIGRATIONS_DIR

cfg = Config()
cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
cfg.set_main_option("sqlalchemy.url", f"sqlite:///{sys.argv[1]}")
command.upgrade(cfg, "head")
command.revision(cfg, message=sys.argv[2], autogenerate=True)
PY
