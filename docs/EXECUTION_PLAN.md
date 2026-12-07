# Execution Plan — Intelligent Data Quality Analysis & Clean-up Tool

## Context

`Intelligent_Data_Quality_Tool_Concept_Architecture.pdf` describes the tool as a web application: a React single-page app, a Java Spring Boot backend, a Python engine, and a PostgreSQL application database. We are changing the stack:

- The product becomes a **Tauri desktop app**, modelled on `/Users/simonmasasi/projects/meeting-assistant`.
- The heavy data work moves to a **Python engine bundled with the app as a sidecar** (a helper process the app starts). Java is dropped.
- **Multi-user with an institution for every user.** Signing in needs the internet the first time. After that the app works offline, and audit logs and findings are uploaded to a central server when the connection returns. Every user belongs to one institution, which is what billing will be based on.
- A **central server** stores users, institutions, devices, audit logs and findings.
- **Later:** a web portal for managing users and for viewing findings from every installed copy of the app.
- **One repository** holds all the parts side by side, the way `/Users/simonmasasi/projects/elle-agent` does: separate sub-projects, one CI job each, uv for Python.

The MVP's goal, success criteria and safety rules are unchanged from the PDF:
- The tool only reads source data. Nothing in a source database is modified.
- Detection uses classical algorithms. The LLM only interprets and explains.
- No credentials or raw sensitive records are sent to the LLM.
- A person reviews and approves every recommendation, and every action is audited.

## Decisions made

| Area | Choice |
|---|---|
| Desktop shell | Tauri v2 (lib/main split, as in meeting-assistant) |
| Desktop UI | React 19, Vite, Tailwind 4, TanStack Query, TanStack Table + virtualization, jotai, react-hook-form + zod, ECharts, lucide (same as elle-agent `frontend/`) |
| Data engine (local) | Python 3.13 FastAPI sidecar packaged with PyInstaller. Uses DuckDB, Polars, PyArrow, RapidFuzz, scikit-learn, SQLAlchemy Core and sqlglot |
| Local store | SQLite in the app data folder (SQLAlchemy + Alembic). DuckDB files for scratch work and cache |
| Secrets on device | OS keychain through the Python `keyring` library. Never plain text in SQLite, which is a known problem in meeting-assistant |
| LLM | Any OpenAI-compatible endpoint (Ollama, LM Studio, llama.cpp server). Qwen is the documented default. The model list comes from `/models`, falling back to `/api/tags`, the same logic as `meeting-assistant/src-tauri/src/commands/models.rs` |
| Central server | FastAPI, PostgreSQL, SQLModel/SQLAlchemy async and Alembic, laid out like elle-agent (`src/modules/<feature>/{models,dtos,services,views}.py`) |
| Web portal (later) | React 19 + Tailwind 4, the same stack as the desktop UI |
| API contracts | Generated from each service's OpenAPI with `openapi-typescript`, replacing elle-agent's hand-maintained interfaces |

## Repository layout (monorepo)

```
data-quality-tool/
├─ pyproject.toml            # uv workspace: members = engine, server, packages/contracts
├─ uv.lock
├─ engine/                   # local Python sidecar (runs on the user's machine)
│  ├─ pyproject.toml
│  ├─ src/engine/
│  │  ├─ main.py             # uvicorn on 127.0.0.1:<port>, bearer-token middleware
│  │  ├─ core/               # config, logging, local db, keyring, job runner
│  │  ├─ modules/
│  │  │  ├─ auth/            # sign-in through server, offline lease, offline unlock
│  │  │  ├─ connections/     # CRUD + test connection (Oracle/PG/MySQL)
│  │  │  ├─ metadata/        # schema → table → column discovery
│  │  │  ├─ jobs/            # async analysis jobs, progress (SSE), cancel
│  │  │  ├─ profiling/       # pushdown SQL profiler + Arrow fetchers
│  │  │  ├─ issues/          # missing, duplicates, fuzzy, format, anomalies
│  │  │  ├─ recommendations/ # LLM client, prompt builders, masking, review
│  │  │  ├─ reports/         # Excel (XlsxWriter) + PDF (ReportLab)
│  │  │  ├─ audit/           # hash-chained local audit log
│  │  │  └─ sync/            # outbox → server uploader
│  │  └─ shared/             # dialects, dtos, masking utils
│  ├─ alembic/               # local SQLite migrations, run at engine start
│  ├─ engine.spec            # PyInstaller (onedir) spec
│  └─ tests/
├─ server/                   # central API (cloud / on-prem)
│  ├─ pyproject.toml
│  ├─ src/server/modules/{auth,institutions,users,devices,sync,findings,usage,health}/
│  ├─ alembic/
│  └─ tests/
├─ packages/contracts/       # shared pydantic models for the sync payloads (engine ⇄ server)
├─ desktop/                  # Tauri app
│  ├─ package.json, vite.config.ts (port 1420)
│  ├─ src/{pages,components,services,atoms,hooks,api/generated}/
│  └─ src-tauri/
│     ├─ src/{lib.rs,main.rs,sidecar.rs,error.rs,commands/}
│     ├─ binaries/           # dq-engine-<target-triple> (PyInstaller output, gitignored)
│     ├─ capabilities/, tauri.conf.json
├─ portal/                   # (Phase 6) web admin + cross-install findings
├─ docker/docker-compose.yml # server Postgres + test source DBs (PG, MySQL, Oracle Free)
├─ scripts/                  # build-engine.sh, gen-types.sh, seed-dirty-data.py
├─ .github/workflows/ci.yml  # jobs: engine, server, desktop, release matrix
├─ CLAUDE.md, README.md
```

## Runtime architecture

```
Tauri (Rust, thin)  ── spawns ──▶  dq-engine sidecar (FastAPI @127.0.0.1:random)
   │  passes {port, session token} to UI via invoke                 │
React UI ── HTTP + SSE (Bearer session token) ─────────────────────▶ │
                                                                    ├─▶ Source DBs (read-only)
                                                                    ├─▶ LLM endpoint (aggregates/masked only)
                                                                    ├─▶ SQLite + DuckDB (local)
                                                                    └─▶ Central server (HTTPS, when online)
```

**The Rust layer stays thin.** Its jobs:
1. Pick a free port and generate a random session token.
2. Start the sidecar with `tauri-plugin-shell` (`externalBin`), wait for `/health`, and expose `get_engine_info` to the UI.
3. Shut the engine down cleanly on exit and restart it if it crashes.
4. Handle file save dialogs for reports, run as a single instance, and run the updater.

All domain logic lives in Python, in one place.

Fixes to make relative to meeting-assistant:
- Turn on a strict CSP, allowing `connect-src` only to `http://127.0.0.1:*`.
- Give the window a real title and identifier.
- Use release-safe resource paths.
- Use a single package manager (pnpm).

## Auth, tenancy, offline mode and sync

**Server data model:** `institutions` (plan, seat limit, `offline_grace_days`), `users` (institution_id, role ∈ {admin, approver, analyst}), `platform_admins`, `devices` (institution_id, user_id, fingerprint, last_seen), `refresh_tokens`, `audit_events`, `findings_*`, `usage_events`.

**First sign-in (needs the internet):**
1. `POST /auth/login` sends the email, password and device info.
2. The server returns:
   - an access token, valid for about 15 minutes;
   - a refresh token, valid for about 30 days and stored in the keychain;
   - an **offline lease**: a JWT signed with Ed25519 containing `sub`, `institution_id`, `role`, `device_id`, and an expiry set to now plus the institution's grace period. The device is registered for billing at the same time.
3. The engine saves an Argon2id verifier of the password locally so the user can unlock the app offline.

**Later starts, offline:**
- The user unlocks with their password, which is checked against the local Argon2id verifier.
- The lease signature is checked against the server's public key, cached from `/auth/jwks`.
- Roles are enforced from the lease.
- When the lease expires the user must reconnect. A revoked user loses access the next time their device contacts the server.

**Audit trail:**
- Every significant action is written to `audit_log` in local SQLite, keyed by a UUIDv7.
- Each entry stores `prev_hash` and `hash`, forming a hash chain per device so tampering is detectable.
- Each entry is also queued in an `outbox` table.

**Sync worker (in the engine):**
- When the server is reachable, it pushes batches to `POST /sync/audit` and `POST /sync/findings`.
- Uploads are idempotent: the server ignores event ids it has already seen and checks that each device's chain is continuous.
- Batches that fail are retried with exponential backoff.
- The UI shows the number of unsynced items and the last sync time.

**What is synced:**
- Audit events.
- Analysis metadata: profiling aggregates, detected issues, recommendations and review decisions.

Raw source rows are **never** synced. Samples are masked or left out, and each institution can turn findings sync off.

**Billing data:** the server derives `usage_events` from synced audit events: analyses run, rows scanned, active devices and active users per institution. Billing is only metered in the MVP, not charged.

## Handling large datasets (core of the engine)

1. **Do the work in the source database.**
   - sqlglot builds one aggregate query per batch of columns: count, nulls, empty strings, min/max/avg/stddev, and length statistics.
   - Distinct counts are exact when the table is small enough and approximate otherwise (Oracle `APPROX_COUNT_DISTINCT`, PG `count(distinct)` on a sample, MySQL on a sample).
   - Top-N value frequencies come from `GROUP BY … ORDER BY count DESC LIMIT N`.
   - Row-level duplicates are found with `GROUP BY <cols> HAVING count(*)>1`, which returns only counts and keys.
2. **Fetch distinct values, not rows.**
   - Fuzzy matching and format checks run on `(value, count)` pairs, which are usually far smaller than the table.
   - Data is streamed as Arrow batches. PostgreSQL uses ADBC, MySQL uses connectorx (no client libraries needed), and Oracle uses `python-oracledb` thin mode (`fetch_df_batches`, no Instant Client needed).
   - The batches land in a DuckDB scratch file, which spills to disk when memory runs low.
3. **Sample when needed.** Options are full scan, a percentage, or N rows: `TABLESAMPLE` on PostgreSQL, `SAMPLE(n)` on Oracle, primary-key-range sampling on MySQL.
4. **Fuzzy matching:**
   - Values are normalised first (trim, case folding, Unicode NFKC).
   - Blocking keys (prefix, sorted tokens, phonetic) stop the comparison from becoming O(n²).
   - RapidFuzz `process.cdist(workers=-1)` with Jaro-Winkler and Levenshtein does the scoring.
   - Matches are grouped into clusters with union-find.
5. **Anomalies:** IQR and z-scores are computed in SQL. scikit-learn's IsolationForest runs on a numeric sample.
6. **Jobs:**
   - Jobs are stored in SQLite and run on a `ProcessPoolExecutor`.
   - Each column or task is a unit of work, with progress and cancellation per unit.
   - Progress streams to the UI over SSE.
   - Source sessions are read-only (`SET TRANSACTION READ ONLY` where supported) and have a statement timeout.
7. **Results:**
   - Results are stored in SQLite.
   - Large result lists are paged from the server to the UI.
   - The UI uses virtualized tables so big result sets stay fast.

## LLM recommendations

- **Inputs:** only column metadata, aggregate statistics, issue summaries, and value examples with PII masked. The masking rules are regex detectors plus columns the user flags as sensitive.
- **Outputs:** structured JSON validated by pydantic, with `explanation`, `suggested_action`, `standardisation_map`, `confidence` (High/Med/Low) and `rationale`.
- **Guardrails in the prompt:** don't invent values, and don't merge values without evidence. Every recommendation must point to a detected issue id.
- **Review:** reviewers can approve, reject or modify each recommendation. Each decision records the reviewer and their role from the lease, and is audited.

## Phased roadmap

Every phase ends with a version that works and is tested, as the PDF requires.

**Phase 0 — Monorepo and skeleton**
- uv workspace, pnpm in `desktop/`, the CLAUDE.md and README conventions.
- The Tauri shell starts a minimal engine and completes the health handshake. The UI shows "engine connected".
- `scripts/build-engine.sh` builds the PyInstaller binary with the target-triple name.
- CI jobs for engine (ruff, mypy, pytest), server (same plus an Alembic check), and desktop (typecheck, lint, vitest, `tauri build`).
- `docker-compose` with the server's Postgres plus PG, MySQL and Oracle Free test databases.

**Phase 1 — Identity, tenancy and connectivity**
- Server: institutions, users, roles, devices, login and refresh, offline lease, JWKS, and a seed admin command.
- Engine: sign-in, offline unlock, keychain storage, local audit chain, outbox and sync worker.
- Engine: connection management (encrypted in the keychain, test connection, read-only check) and metadata discovery.
- **Oracle is tested first** (risk #4 in the PDF).
- Desktop: login screen, Connection Manager, and a schema → table → column picker.

**Phase 2 — Profiling engine**
- Pushdown profiler per dialect, sampling options, Arrow fetch and the DuckDB scratch store.
- Job runner with SSE progress and cancellation, and stored profiling results.
- Analysis Wizard and Profiling views in the UI.

**Phase 3 — Issue detection**
- Missing values and mandatory-field checks, exact duplicates, fuzzy clusters, format checks (whitespace, case, dates, phone numbers, IDs), and validity and anomaly checks.
- Severity and counts for each issue, and a drill-down UI.

**Phase 4 — AI recommendations and dashboard**
- LLM settings screen and model listing.
- Masking layer, prompt builders, recommendation generation and the review workflow.
- Data quality score and dashboard.
- Findings sync to the server.

**Phase 5 — Reports, hardening and MVP release**
- Excel and PDF reports.
- Audit completeness and security review: CSP, keychain, strict localhost binding, log scrubbing.
- Performance tuning against a seeded table of 10–50 million rows.
- Signed installers for macOS (arm64 and x64) and Windows, plus the Tauri updater.
- Installation guide and pilot.

**Phase 6 — Web portal (after MVP)**
- `portal/` app against the same server.
- Institution and user management, device list and revocation.
- Findings across all installed copies of the app.
- Audit search and usage and billing reports.

## Risks (in addition to the PDF's list)

- **PyInstaller packaging of native wheels** (duckdb, pyarrow, rapidfuzz, oracledb, scikit-learn). Prove the build in Phase 0 on each OS, and run a smoke test on the bundled binary in CI.
- **Offline abuse or revocation delay.** Limit it with a short grace period set per institution and a hash-chained audit log.
- **Installer size.** Expect about 150–250 MB from the Python stack. Use a onedir build and exclude unused modules.

## Verification

- **Unit and integration tests:**
  - Engine: `uv run --package engine pytest`, with dialect tests against the docker-compose PG, MySQL and Oracle containers seeded by `scripts/seed-dirty-data.py`. The seed data has known nulls, duplicates, near-duplicate spellings, bad formats and outliers, and the tests assert those exact counts.
  - Server: `uv run --package server pytest`.
  - Desktop: `pnpm -C desktop test`.
- **Performance:** profile a seeded table of 10 million or more rows. Memory must stay bounded and each column must report progress.
- **End-to-end** with `pnpm -C desktop tauri dev`:
  1. Sign in online.
  2. Add an Oracle connection, select columns and run an analysis.
  3. Review the recommendations and export Excel and PDF.
  4. Cut the network, restart the app, unlock offline and run another analysis.
  5. Restore the network and confirm on the server that the audit events and findings arrived exactly once, with an intact hash chain.
- **Safety checks:** test with a non-read-only account and confirm that no write statements reach the source. Capture the LLM payloads in tests and assert that they contain no credentials or unmasked samples.
