# S06 · SQLite recovery per instance

## Speedy acceptance in one run

Keep the normal Dispatcher and its usual workload running. In the separate Windows review checkout, fetch the named ref explicitly (also works in a single-branch clone).

```powershell
Set-Location 'C:\Services\AI\Llama_Dispatcher-Test'
git fetch origin feature/s06-sqlite-online-backup
git switch --detach FETCH_HEAD
.\scripts\s06_speedy_review.ps1
```

The default source is `C:\Services\AI\Llama_Dispatcher\instances\Speedy_S03_Stage\data\metrics.db`. If the active instance lives elsewhere, pass its absolute directory via `-InstancePath`. An absent source stops the run. For the staged historical copy use `-InstancePath .\instances\Speedy_Win`. For the standalone S05 review file use `-InstancePath .\instances\S05_Speedy -Database metrics.s05-review.db`. Each source has its own retention history.

The script displays the selected source, takes one online backup, independently restores the published archive into a new directory and previews retention. It checks SHA-256, SQLite integrity, schema version, all table counts and the execution-run time range. It prints the restored DB path and ends with **`[PASS] S06 restore`**. A mismatch raises an error. The concurrent-commit line reports what SQLite observed on the source connection during the copy. A quiet interval can report `False`; the synchronized WAL regression separately exercises two committed writers during a stepped backup.

The only persistent outputs are private files under `$env:USERPROFILE\Llama_Dispatcher-backups` (override with `-BackupRoot`). The restored copy stays available for DataGrip. Repeating this review creates a new restore directory. Keep the archive for recovery. Once finished inspecting a disposable restore, its printed directory can be removed individually. The script requires neither an API key nor a service restart. Share only the result and counts needed for acceptance.

## CLI and recovery

From a Dispatcher checkout on Windows or WSL:

```text
uv run --frozen python scripts/metrics_backup.py create --instance Speedy_Win
uv run --frozen python scripts/metrics_backup.py verify "<archive.zip>"
uv run --frozen python scripts/metrics_backup.py restore "<archive.zip>" --to "<new-directory>"
uv run --frozen python scripts/metrics_backup.py prune --instance Speedy_Win --keep 7
uv run --frozen python scripts/metrics_backup.py prune --instance Speedy_Win --keep 7 --apply
```

`create` and `prune` accept a checkout-relative instance name or an absolute instance directory, an optional `--database` basename and a private `--store` outside Git. The default store is `~/Llama_Dispatcher-backups`. Each bucket includes a digest of the absolute source path so the review and live copies of an identically named instance stay separate. A relocated archive remains independently restorable without the original path or repository. Supply a fresh restore directory under an existing private parent. This also avoids SQLite opening an old WAL beside a restored database.

1. Open the instance database using SQLite `mode=ro`. Use the existing staging online-copy mechanism. Copy 128 pages per step; a WAL read transaction pins the committed image during the copy. Rollback-journal readers release their lock between steps. The default copy deadline is 120 seconds (`create --timeout SECONDS`). SQLite may maintain WAL shared-memory bookkeeping. The backup never invokes Dispatcher startup or its schema migrator.
2. Close the source. Finalize the private copy in DELETE journal mode. Record `integrity_check`, SHA-256, bytes, `user_version`, row count per table and earliest/latest parseable execution-run timestamps in UTC (null for absent evidence). The private manifest includes source path, instance name, independent instance Git HEAD when available, backup tool checkout HEAD/version and UTC time. The tool revision identifies the software taking the snapshot. Rows retain their original run and engine provenance.
3. Pack only `metrics.db` and `manifest.json` into a unique timestamped ZIP. Extract the actual archive bytes into an isolated database, rehash, reopen and compare the inventory. Publish the completed archive atomically in the same filesystem. Pruning is a separate command. Each restore repeats the extraction and verification before exposing `metrics.db` at the new location. SHA-256 and ZIP CRC detect corruption; keep the unencrypted archive on storage with appropriate user access controls.
4. Size the store for approximately two additional database images during creation. Retained archives and restored copies are additional. Standalone verification, retention and Git preview also need room for one image in the OS temporary directory. During a long WAL read, the source WAL may grow as writers commit. Use a local private filesystem (e.g. NTFS or ext4) with atomic file creation. Disk-full, timeout, failed readback or checksum errors fail the run. Correct the reported problem and retry with the existing earlier archives. An interrupted process may leave private `.s06-*` work directories; these never enter retention. Inspect them after the process has exited.

**Retention.** The default preview keeps the newest seven by UTC filename. Positive `--keep N` is configurable. The preview lists the exact retained and candidate filenames. Both modes restore-check the whole selected set first and check each embedded filename and source. A corrupt or foreign archive with a managed name stops the operation before deletion. Only `--apply` removes listed candidates, one immutable file at a time. An interrupted prune can be rerun. Other streams, unrecognized filenames and restore directories are outside retention.

**Rollback / later reconciliation.** Reverting to the accepted program checkout requires no database action. The full backup restores the exact captured schema and rows, including original run UUIDs, integers, foreign keys and observations with unknown identities. Keep independent archives of historical `Speedy_Win` and `Speedy_S03_Stage`. A future additive import needs a fresh target, source identities, collision checks, PK/FK remapping, row reconciliation and separate owner review. Choosing a schema-compatible binary for a later productive recovery and any productive cut-over remain operator decisions.

## Optional Git snapshot

The private archive provides full recovery. Git configuration history contains authored configuration. For explicitly sharing a **sanitized subset of metrics**, this command builds a portable SQL snapshot by construction. The preview shows its entire payload, destination, exact size and SHA-256. It contains the numeric source schema version, counts for named Dispatcher tables, and per-proxy-request prompt/completion token counts, duration, TTFT and HTTP status in row order. Missing columns become SQL NULL. Unexpected text in numeric fields is refused. Even timing and workload volumes may be private; review the payload for the intended audience.

```powershell
$archive = '<full path printed by create>'
$to = 'D:\PrivateArchives\speedy-metrics-001.git'  # new directory, parent exists
$review = uv run --frozen python scripts/metrics_backup.py git-snapshot $archive --to $to | ConvertFrom-Json
$review.sql
$review | Select-Object destination,bytes,sha256,max_repository_bytes
# After reviewing the SQL, size and destination, authorize this exact export:
uv run --frozen python scripts/metrics_backup.py git-snapshot $archive --to $to --approve-sha256 $review.sha256
```

The command creates a new local, bare Git repository with a single commit containing only `snapshot.sql`. Its maximum payload is 1 MiB and its maximum repository size is 2 MiB (sum of file sizes). It reports actual growth. Existing destinations are refused; additional archives require separate destinations and explicit approval. No remote, push, live SQLite pages, sidecars, arbitrary table names, prompts, client IDs, paths, keys or free-text values enter the publication. Larger/full backups belong in private external storage. A failed Git operation may leave a sibling `.s06-git-*` staging directory for inspection.

Clone the selected repository into a fresh directory and use SQLite's `.read snapshot.sql` on a new empty DB to reconstruct the sanitized tables. Use the full ZIP for Dispatcher recovery. The Git subset intentionally lacks identifying fields and the rest of the operational schema.

## Verification evidence

Two synchronized SQLite writers committed during a multi-page WAL backup. The restored paired tables both held the pre-commit state and the live database held both subsequent transactions. The v8 and v12 tests compare every original row and column and query a compatibility view after restoration. Further tests cover refusal to overwrite, SHA/inventory corruption, insufficient space, timeout, retention scope, Git size/approval and cloning/replaying the sanitized SQL. The native PowerShell entry point runs on a disposable v12 fixture when PowerShell is available.

One local synthetic v8 sample had eight tables and an 81,920-byte DB. Its sanitized SQL used 619 bytes; the fresh single-commit bare repository occupied 589 bytes summed across its files on Linux. Object packing, Git version and filesystem allocation affect actual storage. The Dispatcher repository receives no metric data. Speedy workload acceptance is recorded separately in the review PR.
