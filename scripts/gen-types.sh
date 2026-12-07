#!/usr/bin/env bash
# Regenerate TypeScript types from the engine's OpenAPI schema.
# Run after changing any engine route or DTO; CI fails if the output drifts.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCHEMA="$(mktemp -t engine-openapi.XXXXXX).json"
trap 'rm -f "$SCHEMA"' EXIT

cd "$ROOT"
uv run --package dq-engine python -m engine.openapi > "$SCHEMA"
corepack pnpm -C desktop exec openapi-typescript "$SCHEMA" -o src/api/generated/engine.ts
