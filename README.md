# Data Quality Tool

Desktop app that connects to Oracle, PostgreSQL and MySQL databases, profiles
selected tables, detects data quality issues with classical algorithms, and uses
a local LLM (Qwen via any OpenAI-compatible endpoint) to explain them and
suggest clean-ups for a person to review. Source data is only ever read.

See [`docs/EXECUTION_PLAN.md`](docs/EXECUTION_PLAN.md) for the architecture and
roadmap, and the original concept note in
`Intelligent_Data_Quality_Tool_Concept_Architecture.pdf`.

## Layout

| Path | What it is |
|---|---|
| `engine/` | Python FastAPI sidecar that runs on the user's machine (profiling, detection, LLM, local store). Started by the desktop shell. |
| `server/` | Central FastAPI + PostgreSQL API: institutions, users, devices, audit and findings sync. |
| `packages/contracts/` | Pydantic models shared by engine and server. |
| `desktop/` | Tauri v2 app: React 19 UI in `src/`, thin Rust shell in `src-tauri/`. |
| `docker/` | Local Postgres for the server, plus PG/MySQL/Oracle source DBs to analyse. |
| `scripts/` | `gen-types.sh` (engine OpenAPI → TS types), `engine-migration.sh` (local SQLite migrations), `build-engine.sh` (PyInstaller bundle). |

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (Python 3.13 is installed by uv)
- Node 22 with corepack (`corepack pnpm …`, pnpm version pinned in `desktop/package.json`)
- Rust stable, plus the [Tauri system prerequisites](https://v2.tauri.app/start/prerequisites/)
- Docker (for the server DB and test source DBs)

## Run

```bash
uv sync --all-packages                 # Python workspace → .venv/
corepack pnpm -C desktop install

# Desktop app. In dev the shell runs the engine from .venv, so engine edits
# only need an app restart, not a rebuild.
corepack pnpm -C desktop tauri dev

# Central server: sign-in, devices, audit sync (needed for the first sign-in on a device)
docker compose -f docker/docker-compose.yml up -d server-db
cd server && uv run alembic upgrade head && uv run dq-server
```

Create an institution and users (until the web portal exists):

```bash
cd server
uv run python -m server.cli create-institution "Demo Bank" --slug demo --grace-days 7
uv run python -m server.cli create-user --institution demo --email analyst@demo.local --name "Asha Analyst" --role analyst
uv run python -m server.cli list-users
uv run python -m server.cli revoke-device <device-id>
```

Source databases for testing: `docker compose -f docker/docker-compose.yml --profile sources up -d`
(PostgreSQL on 5440, MySQL on 3307, Oracle Free on 1521 / service `FREEPDB1`; `source`/`source` owns the
data, and the engine tests create a SELECT-only `reader`/`reader` account).

## How the desktop app talks to the engine

1. The Rust shell spawns the engine with a random per-launch token in
   `DQ_ENGINE_TOKEN` and a pipe on its stdin.
2. The engine binds `127.0.0.1` on an OS-assigned port and prints
   `DQ_ENGINE_READY {"port":…,"pid":…,"version":…}`.
3. The UI gets `{baseUrl, token}` from the `get_engine_status` command (and
   `engine-status` events) and calls the engine over HTTP with
   `Authorization: Bearer <token>`. Every route except `/health` requires it.
4. If the engine crashes the shell restarts it (3 attempts). If the shell
   exits or crashes, the engine sees stdin close and exits too.

## Sign-in, offline use and audit sync

- **First sign-in needs the server.** It returns an access token, a refresh token (kept in the OS keychain) and an
  Ed25519-signed **offline lease** valid for the institution's grace period. The device is registered for billing.
- **Offline**, the engine checks the password against a local Argon2id verifier and the lease against the server's
  cached public key (JWKS). Roles come from the lease. When it expires, the user must reconnect.
- **Signing out locks the app.** The refresh token stays in the keychain, so an offline session reconnects and syncs
  on its own once the server is reachable again.
- **Audit log:** every action is appended to a hash-chained log in local SQLite; rows with `synced_at IS NULL` are the
  outbox. The sync worker uploads them (idempotently); the server re-verifies the chain and flags any break on the device.
- **Revocation:** a 403 from the server (user disabled, device revoked) ends the session and wipes offline access.
- Source connections are per user; their passwords live in the keychain. Every source session is read-only at the
  database level (PG `default_transaction_read_only`, MySQL `SET SESSION TRANSACTION READ ONLY`, Oracle
  `SET TRANSACTION READ ONLY`) with a statement timeout.

## Checks

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy engine/src server/src packages/contracts/src
uv run --package dq-engine pytest engine   # source-DB tests skip unless the `sources` containers run
uv run --package dq-server pytest server   # needs the server-db container
corepack pnpm -C desktop typecheck && corepack pnpm -C desktop lint && corepack pnpm -C desktop test
(cd desktop/src-tauri && cargo fmt --check && cargo clippy --all-targets -- -D warnings)
uv run --package dq-engine dq-engine --self-check   # exercises every native data library
```
