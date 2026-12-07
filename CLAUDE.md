# CLAUDE.md

Monorepo for the Data Quality Tool. Plan and roadmap: `docs/EXECUTION_PLAN.md`. Commands: `README.md`.

## Ground rules (from the concept note — do not relax)
- Source databases are **read-only**. Never generate or run writes against them.
- Detection is deterministic (SQL, RapidFuzz, scikit-learn). The LLM only explains and recommends from aggregates.
- Never send credentials or unmasked sample values to the LLM, and never sync raw source rows to the server.
- Every significant action is audited.

## Conventions
- Python: uv workspace (`engine`, `server`, `packages/contracts`), Python 3.13, ruff + mypy strict.
  Feature code goes in `src/<pkg>/modules/<feature>/{models,dtos,services,views}.py`; routers are mounted in `shared/routes.py` under `/api`.
- Wire models subclass `dq_contracts.ApiModel` (snake_case in Python, camelCase JSON). Models crossing engine ⇄ server live in `packages/contracts`.
- After changing engine routes or DTOs run `./scripts/gen-types.sh`; the UI imports types from `desktop/src/api/generated/engine.ts` (never hand-edit).
- Engine stdout is reserved for the `DQ_ENGINE_READY` handshake line; log to stderr/logging only.
- Desktop: one file per domain in `desktop/src/services/` wrapping engine calls; TanStack Query hooks in `src/hooks/`. Keep the Rust shell thin — domain logic belongs in the engine.
- Use `corepack pnpm` (not npm/yarn) in `desktop/`.
- UI colours: use the semantic tokens in `desktop/src/index.css` (`bg-canvas`/`bg-surface`/`bg-subtle`, `text-fg`/`text-fg-muted`…, `border-line`, `text-accent`), never raw `slate-*`, so dark mode keeps working. Tinted states (red/amber/emerald/sky) need a `dark:` variant.
- Engine errors: raise `engine.core.errors` subclasses (`SignInRequired`, `Forbidden`, `NotFound`, `Unavailable`, …); the UI branches on `code`, so keep codes stable.
- Every engine route that touches user data calls `ctx.auth.require_session()` (optionally with roles) first.
- Record significant actions with `ctx.audit.record(action, user_id=..., institution_id=..., ...)`. Actions are dotted verbs (`connection.created`). Never put secrets or raw source values in `details`.
- Secrets (refresh tokens, DB passwords) go through `SecretStore` (OS keychain), never SQLite or logs. Redact driver errors with `shared.dialects.redact`.
- Source DB access only through `ConnectionService.engine()` (read-only, statement timeout). Catalog queries per dialect live in `modules/metadata/services.py`; Oracle names keep their stored case.
- Engine local schema changes: edit models, then `./scripts/engine-migration.sh "message"`. Server: `cd server && uv run alembic revision --autogenerate -m "..."`.
