# Review all Speedy measurement history in DataGrip

The accepted single-source restore on Speedy showed Strata records from November 2, 2026 onward. Each ZIP covers the selected database. The historical Speedy_Win instance previously staged in PR #32 has its own SQLite file. This trial reads both originals with the online backup API and publishes one new, private review database.

## Run on Speedy

In PowerShell, from the **review checkout**, run:

```powershell
Set-Location 'C:\Services\AI\Llama_Dispatcher-Test'
git fetch origin feature/s06-sqlite-online-backup
git switch --detach FETCH_HEAD
uv run --frozen python scripts/s06_history_review.py
```

The first lines show the exact inputs. A successful run ends with `[PASS] Combined history review` and the full DataGrip path. The output is always a fresh `C:\Services\AI\Llama_Dispatcher\instances\S06_History_Review_<unique>\data\metrics.db`. The directory is reserved exclusively and the file appears only after verification. If the Services checkout is a Git repository, Git must confirm that the output is ignored. No service changes or keys are needed. A failed run can leave an empty review directory. Rerunning produces a fresh independent trial.

| Source | Default location and treatment |
| --- | --- |
| `strata_stage` | `C:\Services\AI\Llama_Dispatcher\instances\Speedy_S03_Stage\data\metrics.db`. The trial starts with a copy and migrates that copy to the current schema. It verifies the original columns and rows before importing history. |
| `legacy_instance` | `C:\llama-cpp\Llama_Dispatcher\instances\Speedy_Win\data\metrics.db`. Adds historical measurements to the shared Dispatcher tables. Preserves run UUIDs, remaps numeric primary and foreign keys, keeps original unknown values and verifies the imported columns. |
| `root_original`, `root_vN` | Existing `data\metrics.db` and `data\metrics_vN.db` files directly under the old checkout. Earlier layouts differ and generations can overlap. Each has its own clearly labelled tables inside the same DB. Source rowids, values, row counts and original table definitions are recorded or checked. |
| `previous_stage` | If present on Windows, the S03 Stage DB under `%USERPROFILE%\Llama_Dispatcher\instances`. This is retained as separate archival evidence when its path identifies a different file. Its rows may also exist in the current Stage. |

`--stage-db`, `--legacy-checkout`, `--legacy-instance-db`, `--previous-stage-db` and `--services` override the corresponding defaults. The source inventory is scoped to these locations. Other instance names, standalone S05 review databases and manual backup files are outside this trial. The input snapshots are taken one after another. A subsequent Stage commit belongs to the next snapshot.

## Inspect the result

Open the printed file in DataGrip. Start with these two queries:

```sql
SELECT history_source, observation, COUNT(*) AS observations,
       MIN(recorded_at) AS first_record, MAX(recorded_at) AS last_record
FROM v_history_review_inference
GROUP BY history_source, observation
ORDER BY first_record;

SELECT history_source, timestamp, test_type, ctx_size, tokens_per_s
FROM v_history_review_bench
ORDER BY timestamp, history_source;
```

`v_history_review_inference` shows token counts, recorded duration in seconds and decode rate where available. Keep the observation method when comparing experiments: proxy elapsed time includes work outside native decoding, and the same request can appear at both layers. Archived measurements with ambiguous duration units show NULL in that column. Use `v_history_review_proxy` for complete proxy rows from the two canonical inputs; `v_backend_native_requests` shows the Stage native history if it was collected in that DB. Bench/eval-only periods may have no inference rows.

For a file-by-file completeness check:

```sql
SELECT source, path, source_schema, original_table, source_rows, review_table, id_offset
FROM v_history_review_inventory
ORDER BY source, original_table;
```

The SHA-256 of each input snapshot is in `history_review_sources`. Values from distinct raw generations remain identifiable even if run IDs overlap. Compare each file separately before forming totals. A duplicate run UUID between the two canonical inputs, an unmapped populated historical table, a changed foreign-key violation, or a failed row comparison stops publication. The tool never guesses client identities.

## Eventual operating location

The operational checkout remains **`C:\Services\AI\Llama_Dispatcher`**. The proposed canonical instance DB is `instances\Speedy_Win\data\metrics.db` beneath it. First review the dates, counts, archives and any overlap in this trial. At a separately approved cut-over, take fresh verified backups at the final write boundary, rebuild and reconcile the latest data, validate the intended writer and keep the previous instance and backups available for rollback. An earlier review DB will be missing commits made after its snapshots.
