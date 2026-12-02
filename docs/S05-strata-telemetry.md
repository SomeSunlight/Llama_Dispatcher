# S05 — native Strata telemetry (#13)

Review candidate, not live acceptance. S04 accepted at ee81597, documentary
closure 9b3ede3. No productive database is opened by the review command.
No engine, Dispatcher listener, Caddy change, calibration, Prometheus or
Grafana service is started. No automatic merge.

## Source contract and evidence

Source inspection (not an experiment on Speedy): upstream Niko1221/Strata
[server.py, commit 03bb4f4](https://github.com/Niko1221/Strata/blob/03bb4f48bad58361bd44a3a5b360fa20ab0de6a8/terminal/serve/server.py#L5540-L5604),
[request settlement](https://github.com/Niko1221/Strata/blob/03bb4f48bad58361bd44a3a5b360fa20ab0de6a8/terminal/serve/server.py#L6782-L6840),
[HTTP routes](https://github.com/Niko1221/Strata/blob/03bb4f48bad58361bd44a3a5b360fa20ab0de6a8/terminal/serve/server.py#L7741-L7770),
[hardware sampler](https://github.com/Niko1221/Strata/blob/03bb4f48bad58361bd44a3a5b360fa20ab0de6a8/terminal/serve/telemetry.py#L1784-L1878)
and [conversation cache](https://github.com/Niko1221/Strata/blob/03bb4f48bad58361bd44a3a5b360fa20ab0de6a8/terminal/serve/server_parts/engines.py#L402-L414).
The actual installed Speedy version and its returned field coverage are unknown.

- Authenticated JSON GET /metrics?requests=all: current source retains up to 500
  completed/settled records (12 by default), newest first. Native record id is
  a truncated random UUID; time is server-side request **start**, not finish.
  totals.since is a fractional epoch initialized with server counters, not a
  physical engine start. Native engine gen can change within that server.
  Server epoch and endpoint plus ID are the persistent deduplication key.
  No ID/epoch: count unidentified records in scrape; do not fabricate one
  from timestamps, content, counts or order. Overlapping observations retain
  the first observed immutable finalized row; no guessing missing later values.
  A restarted server may have the same model; a replaced engine can have a
  new gen without reset of totals. No claim of complete history when requests
  fall out of the bounded ring between polls.
- prompt_tokens is tokens seen (can be fewer on cancellation), prompt_total
  is rendered input length, prompt_read is newly read, reused is native
  reported cache reuse. Do not infer read = total - reused. output_tokens
  is server output count; engine_generated and decode_tok_s are the engine's
  counters/clock. prompt_ms/decode_ms in milliseconds; first_engine_token_s
  and duration_s in seconds. The computed read throughput divides actual
  prompt_read by reported prompt_ms, not the full prompt length. It is a
  derived indicator, not directly reported throughput. Ratios undefined for
  zero/missing denominators. hit_rate is expert VRAM hits/lookups, NOT
  conversation cache; pcie_share is routed work outside the local VRAM hit
  accounting, not PCIe bus utilization. Draft counts and timings missing
  at request level are NULL, even if totals contain zero.
- Totals are cumulative server-reported values, not interval deltas; upstream
  sums missing values as zero in several counters. A zero total therefore
  does not establish that every contributing request reported a zero.
  Conversation cache parked/budget/slots and rolling history counts are
  gauges; parks/restores/evictions and cumulative tokens are reported
  counters. No cross-engine or cross-epoch deltas. No raw logs.
- Hardware values are current cached native sensor readings, not exact
  timestamped samples; collected_at is UTC observer time, source_at remains
  NULL for hardware. metrics.time is the server snapshot epoch; it is NOT
  the GPU sensor timestamp. GPU memory and RAM are bytes, utilization
  percent, PCIe throughput MiB/s (NVML KB/s divided by 1024; Intel
  implementation uses bytes / 2**20). Aggregate GPU readings may be
  sums/means/max across cards; per-card readings are separate.
  No inferred WDDM pressure, no synthetic GPU occupancy, no VRAM prediction.
  Native startup commit warning is only a presence flag when supplied;
  absent means unknown, and the warning text is never stored.
- /v1/status independently reports service, model, version, started
  (whole seconds), uptime, concurrency and activity. activity.requests
  includes active work; gauge, not completion counter. Last timings cannot
  be joined to a history item without an explicit shared ID. Deliberately
  omit them instead of double counting. No cross-response association of
  started with totals.since, because a restart may occur between requests.
- Model/version in scrape are **at collection**, not attributed to old
  ring entries. Request gen is preserved separately. Quantization,
  effective config and physical engine lifetime remain unknown unless
  future verified sources supply them. No model inference from alias.
- Newer /v1/telemetry exists upstream, but is not proven on Speedy.
  Prometheus gauges/labels duplicate the same data; /api/requests can expose
  prompts and answers and is never queried. No /props, log or configuration
  payload capture. Only fixed allowlisted scalar data is persisted.

## Storage and operation

Additive schema v11: backend_native_scrapes, backend_native_requests and
nullable native_scrape_id on S04 backend_metric_samples. No history
backfill, no changes to proxy attribution or old views. Existing S04 sample
rows keep NULL scrape links. Every scrape (including HTTP/transport failures)
and its allowlisted samples/new requests are atomic. Existing schema v10
files upgrade only on opening them with this new build; do not open production
or historical databases during review. To reproduce exactly the accepted v10
S04 review, use its pinned S04 commit: the migration helper on S05 follows
SCHEMA_VERSION=11. Rollback is to the untouched prior
installation/database; never downgrade v11 in place. Source and observer time
are separate; periodic gauges, cumulative native reported counters, and
individual settled requests have different storage semantics.

Default-off integration: serve --strata-config ... --strata-telemetry
opts in to 60-second sequential GETs on the existing attached endpoint
and DB. No new routes. SQLite writes run in a worker, not on the inference
event loop. Separate endpoint backoff (up to one hour) for actual failures;
partial usable snapshots remain on normal cadence. Five-second absolute
HTTP deadline, no redirects/proxy environment, 2 MiB response maximum,
500 history rows and 32 cards maximum per scrape; no automatic inference.
Strata may activate its native hardware sampler when monitored: actual
overhead on Speedy must be observed. No delete or VACUUM: until S06 has
approved retention/reconciliation, stop collector at a 512 MiB total DB
page budget (can exceed by one bounded transaction), leaving proxy alive.
An already larger DB will not collect. This is a safety cap, not a retention
policy. Attached collector shutdown waits for the bounded in-flight scrape
and transaction. Native key only in memory; no raw responses, arbitrary
labels or error bodies. Integrated mode stores no new client ID on native
records: upstream uses separate UUID generation for [native history](https://github.com/Niko1221/Strata/blob/03bb4f48bad58361bd44a3a5b360fa20ab0de6a8/terminal/serve/server.py#L6323-L6324) and [OpenAI chat completion IDs](https://github.com/Niko1221/Strata/blob/03bb4f48bad58361bd44a3a5b360fa20ab0de6a8/terminal/serve/server.py#L7122). No common explicit join key has been verified. Direct and routed requests are both seen,
but route origin remains unknown. S04 dispatcher requests keep their
authenticated client ID independently.

## Speedy review — PowerShell, existing Strata running

From the separate review checkout; no need to stop anything or touch S04 data.

```powershell
Set-Location 'C:\Services\AI\Llama_Dispatcher-Test'
git status --short
git fetch origin
git switch --track origin/feature/13-strata-native-telemetry
uv sync --frozen
if (-not $env:STRATA_NATIVE_KEY) {
    $secret = Read-Host 'Existing native Strata API key' -AsSecureString
    $env:STRATA_NATIVE_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
}
uv run --frozen python scripts/s05_review_telemetry.py --seconds 300 --interval 30
```

If the local review branch already exists, use git switch feature/13-strata-native-telemetry
and git pull --ff-only instead of creating the tracking branch again.
Use the **native** key, not the Goose S02 client key; do not send either.
If the previous S03 DPAPI-protected native key file still exists and is valid
for the current Windows account, the prompt can be replaced by this optional
read-only alternative (same decryption as s03_speedy_gateway.ps1):

```powershell
$secure = ConvertTo-SecureString -String ((Get-Content -LiteralPath 'C:\Caddy\speedy-api-key.dpapi' -Raw).Trim())
$env:STRATA_NATIVE_KEY = [System.Net.NetworkCredential]::new('', $secure).Password
```

Do not print the variable; if the old key is no longer valid use the current
native key via Read-Host.
Native endpoint defaults to http://127.0.0.1:8080 (override --endpoint only
for another actual loopback port). No other HTTP calls than the two GETs.
While it runs, use your existing productive Goose or Open WebUI normally;
if desired use the existing direct Strata route too. The review script does
not generate any inference. It creates exclusively:
instances/S05_Speedy/data/metrics.s05-review.db (ignored instance tree).
It refuses an existing destination unless --resume explicitly selects a
matching S05 marker and schema. To test collector restart and overlap:

```powershell
uv run --frozen python scripts/s05_review_telemetry.py --resume --seconds 180 --interval 30
Remove-Item Env:STRATA_NATIVE_KEY -ErrorAction SilentlyContinue
```

With no intervening requests, new native requests should be zero on the
first resumed metrics scrape. With actual traffic, only unseen IDs should
be added. Each scrape and each collector observation session is still
recorded. Ctrl+C stops only the observer; it may finish one in-flight
transaction. Use --name S05_AnotherTrial for a new DB. No old DB is copied.
If no usable metrics response is observed, the review exits nonzero and
keeps diagnostic rows. Do not paste keys, raw payloads or logs.

## DataGrip (read-only on metrics.s05-review.db)

```sql
PRAGMA user_version;
PRAGMA integrity_check;
PRAGMA foreign_key_check;
SELECT * FROM v_backend_native_scrapes ORDER BY id DESC LIMIT 30;

-- Request chronology and explicit separation of throughput and cache types.
SELECT started_at, native_request_id, engine_generation, model_at_scrape,
       prompt_total, prompt_read, reused, output_tokens, engine_generated,
       prompt_ms, prompt_read_tok_s, decode_ms, decode_tok_s,
       first_engine_token_s, duration_s, reused_prompt_fraction,
       expert_vram_hit_fraction, routed_pcie_fraction,
       drafts_offered, drafts_accepted, draft_acceptance_fraction
FROM v_backend_native_requests ORDER BY started_at DESC LIMIT 30;

-- No duplicated identity; expect no rows.
SELECT endpoint, server_epoch, native_request_id, COUNT(*) AS copies
FROM backend_native_requests GROUP BY 1,2,3 HAVING COUNT(*) > 1;

-- Native sensors / queue by collection time; NULL remains unknown.
SELECT collected_at, metric_name, value, unit, method, source_at
FROM v_backend_native_samples
WHERE metric_name IN ('hardware.gpu_util','hardware.gpu_mem_used',
                      'hardware.ram_used','hardware.cpu','live.queued',
                      'hardware.gpu_pcie_rx_mb','engine.commit_warning_present')
ORDER BY collected_at DESC, metric_name LIMIT 100;

-- Raw cumulative counter snapshots, NOT interval throughput or exact cache coverage.
SELECT collected_at,server_epoch,metric_name,value,unit
FROM v_backend_native_samples WHERE method='cumulative_native_reported'
ORDER BY server_epoch,collected_at,metric_name LIMIT 200;

-- Group only the observed server generation, no invented model attribution.
SELECT endpoint,server_epoch,engine_generation,COUNT(*) AS records,
       COUNT(decode_tok_s) AS decode_known,AVG(decode_tok_s) AS mean_decode_tok_s,
       COUNT(prompt_read_tok_s) AS prompt_known,AVG(prompt_read_tok_s) AS mean_read_tok_s,
       COUNT(reused_prompt_fraction) AS cache_known,AVG(reused_prompt_fraction) AS mean_reused_fraction
FROM v_backend_native_requests GROUP BY 1,2,3;

-- Separate Dispatcher audit (empty in standalone collector DB; populated only
-- if a test Dispatcher is explicitly enabled later).
SELECT request_id,client_id,client_model,target_model,prompt_tokens,
       completion_tokens,ttft,duration,outcome FROM v_engine_requests
ORDER BY request_id DESC LIMIT 20;
```

Inspect scrape failures, missing fields and ring coverage, not just row totals.
Send the sanitized console summary, schema/integrity results, observed native
version and counts of known/unknown fields. No need for engine restart,
Goose reconfiguration, original data or secret. Actual native version, real
field semantics on Speedy, inference impact and end-to-end client correlation
remain acceptance questions. Synthetic unit tests are not native experiments.

## Automated evidence

Initial run 46921005602: Ubuntu passed (including ContextCanon), Windows
failed one isolated-path test because a trusted Windows TEMP root could have
an 8.3 alias. The fix canonicalizes the trusted root before checking every
child for symbolic links/junctions and redirection. Exact code head a45c11f
[run 46921399786](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46921399786):
Ubuntu and Windows green, 123 tests on each (one Windows platform skip).
No drift in generated ContextCanon outputs. No real Strata requests were made
by CI. Final documentation checkpoint verification belongs to PR #40.
