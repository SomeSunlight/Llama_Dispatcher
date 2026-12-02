# S04 — engine-neutral provenance (#12)

Accepted in PR #38 (`ee81597`, 2026-12-02); the owner verified the offline copy
migration on Speedy and inspected historical results and new empty tables in
DataGrip. This is not a productive migration or live telemetry acceptance.
Schema v10 extends the established v8/v9 histories without
backfilling engine identity, process ownership, session IDs or configuration.
The new tables have no historical rows. All original tables and columns
remain; the old views remain available. Earlier pre-v8 compatibility
migration copies only previously recorded values into newly added columns.

## Meaning of the new evidence

- `backend_sessions`: Dispatcher-side recording context, not the external
  engine's physical lifetime. The managed llama.cpp session references the
  immutable legacy execution run (generated launch intent). Attached Strata
  has its own observation session and **NULL** legacy and engine run IDs.
  A Dispatcher restart creates a new observation session, not a claimed engine
  restart. A session ID is reused for requests within one session; registration
  of the same identity is idempotent. The endpoint is the configured
  routing target; Dispatcher platform and machine GUID refer to the observer,
  not necessarily the remote engine's OS or machine.
- `backend_lifecycle_events`: observed Dispatcher actions and process outcomes
  (launch requested, spawn success/failure, exit, stop/switch/shutdown request,
  early exit; listener log when recognized), attach open/close and explicit
  HTTP discovery. Attachment closure is not native shutdown. A missing exit
  event after forced termination is unknown, not a successful stop.
  Source and collection timestamps are distinct; source time stays NULL
  unless independently supplied. No new polling.
- Existing `execution_runs` contains generated CLI/startup parameters and
  preset hash/content. `v_engine_model_config` distinguishes compiled model
  intent, generated args in single profile mode and logged router child args.
  Historical argument source is unknown. Engine-logged arguments are not proof
  that every option was honored. In S03 the consumed attach-file SHA-256
  identifies the exact loaded artifact; the system does not pretend this
  proves the original role declaration or actual native configuration.
  `v_engine_configuration` separates generated managed startup settings, the
  safe loaded attach alias policy and known native facts from an explicit HTTP
  probe. No raw attach credentials or request payloads are stored. A probe is
  not evidence of applied per-request sampling parameters. S07 supplies the
  canonical declared/generated LaunchPlan distinction; no missing declaration
  is reconstructed.
- `v_engine_requests`: original client safe controls, resolved alias policy,
  prepared outgoing controls, forwarded controls only when upstream HTTP
  headers were received, and separately nullable engine-observed parameters.
  HTTP response is not proof the engine honored the controls; a failed transport
  does not prove whether bytes reached the server. No payload capture; free-text
  stop strings and arbitrary extension values are omitted. The existing
  proxy summary remains a compatibility view. New outcomes distinguish
  interrupted, transport error, HTTP error and complete response transport.
  A hard kill before final audit may leave no request row; no inference is
  reconstructed from missing data. Native usage is still recorded in the
  existing request statistics where available.
- `backend_metric_samples` is the engine-neutral storage contract for S05;
  no native metric ingestion, polling, retention deletion or synthetic samples
  are implemented here. Historical native inference and proxy rows are not
  deduplicated or joined speculatively. Retain all data until explicit S06
  backup/reconciliation/retention policy.

All S04 schema DDL and version changes execute inside one SQLite transaction.
A newer schema is refused; failure rolls back the transition. No live DB
should be opened by the new Dispatcher before its own explicit backup and
cut-over gate. The old executable is not a safe writer of a v10 database
(it can reset user_version to 9); rollback uses the untouched pre-migration
copy, never a downgrade in place.

## Repeatable offline migration review — no engines or keys

From the existing separate review checkout, with the staged historical instance
offline and unchanged:

```powershell
Set-Location 'C:\Services\AI\Llama_Dispatcher-Test'
git fetch origin
git switch main
git pull --ff-only origin main
uv sync --frozen
$source = Join-Path (Get-Location) 'instances\Speedy_Win\data\metrics.db'
$copy = Join-Path (Get-Location) 'instances\Speedy_Win\data\metrics.s04-review.db'
uv run --frozen python scripts/s04_review_migration.py --source "$source" --destination "$copy"
```

The destination **must not exist** (choose a new name for each repetition).
The script opens the source read-only, uses SQLite online backup to create a
separate file, verifies integrity, migrates that file to v10, compares every
original column and row against the pinned source snapshot, checks unchanged
foreign-key violations, verifies no fabricated provenance rows, reopens the
copy for an idempotence check and checks new views. It prints counts, never
row contents. Do not start Dispatcher from the review file or copy it over
the historical or productive DB. Failed review destinations must not be used.
An offline source avoids WAL shared-memory side effects.

Open only `metrics.s04-review.db` as a read-only SQLite data source in DataGrip.
Refresh schema and inspect:

```sql
PRAGMA user_version;
PRAGMA integrity_check;
SELECT * FROM v_engine_runs ORDER BY timestamp DESC LIMIT 20;
SELECT * FROM v_engine_requests ORDER BY request_id DESC LIMIT 20;
SELECT * FROM v_engine_model_config LIMIT 20;
SELECT * FROM v_engine_inference_metrics LIMIT 20;
SELECT * FROM v_engine_sessions;
SELECT * FROM v_engine_lifecycle;
SELECT * FROM v_engine_configuration;
SELECT * FROM backend_metric_samples;
```

On the historical-only copy, the last four queries should be empty. Existing
historical measurements remain visible, with unknown S04 evidence NULL.
Send the sanitized console summary and any observations; no DB contents,
prompts or keys are needed. No production migration, no history merge, no
engine startup, no changes to S05–S10, updater or Swift.
