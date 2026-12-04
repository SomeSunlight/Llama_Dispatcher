# S05 — engine-neutral telemetry foundation, first Strata adapter (#13)

Technical review complete on owner direction (2026-12-04); isolated live acceptance evidence below, publication/production cut-over separate. S04 accepted at ee81597, documentary
closure 9b3ede3. No productive database is opened by the review command.
No engine, Dispatcher listener, Caddy change, calibration, Prometheus or
Grafana service is started. No automatic merge.

## Refined target and acceptance (owner direction, 2026-12-03)

**Historical target (2026-12-03):** the refined contract is now implemented in v12; the v11 section below remains historical. The closure disposition below supersedes the earlier trial gates.
The goal is a trustworthy telemetry foundation for real Hermes workflows, not
a Strata tuning project or a universal monitoring platform.

### Evidence and design principles

- Owner's isolated Speedy review of Strata 0.1.44.1: schema v11 and samples
  available, 152 history records received but all unidentified; upstream tag
  [v0.1.44.1](https://github.com/Niko1221/Strata/blob/v0.1.44.1/serve/server.py#L4448-L4465)
  confirms absent history IDs. After a separate owner-controlled update,
  12 native requests were returned and stored; duplicate-identity query
  returned no rows. The native dump reports engine 0.1.72, model
  qwen3.8-flash-next-iq3_s, context 131072, INT8 KV, kv_resident 32768,
  7247/24576 expert slots, 17408 MiB conversation-cache budget, RTX 3090
  24 GiB and about 128 GiB system RAM. This is a snapshot, not a capacity
  qualification. The dump reports three parked conversations and zero restores.
  Request and cumulative token counts agree for that observed history.
  No proven per-request proxy/native join, integrated runtime acceptance or
  restart-dedup experiment with IDs yet. Server release and engine build are
  separate identities; v0.2.24 is the upstream reference examined, not
  independently confirmed as the installed server release by this dump.
- Performance measurements without load and configuration context are
  incomplete. Never equate open HTTP calls, queued requests, occupied slots,
  active decoding slots and configured concurrency.
- Dispatcher owns a small engine-neutral information model. Engines supply
  adapter-specific evidence; do not require other engines to emulate Strata.
- Prefer measurements independently obtained at the Dispatcher boundary when
  reliable and inexpensive. Do not estimate hidden engine measurements.
- Optimize for simple, maintainable, deterministic code and proportional
  tests. Real Hermes project work (tools, CLI, MCP and web access) is the
  owner's priority for the coming months; no sustained benchmark campaign.

### Minimal information contract (required)

| Scope | Common core, if observable | Native extensions / limits |
| --- | --- | --- |
| Dispatcher request | Authenticated client, requested alias/target, outcome, UTC interval and monotonic duration, observable first content/token timing with existing definition, usage token counts and their source, overlapping routed calls per target | Reuse S04 and existing proxy instrumentation; add only missing reliable facts. A proxy overlap does not prove engine concurrency; bypass traffic is invisible. No tokenizer guesses. |
| Native completed request | Backend/source identity, server epoch and native ID, reported interval or start/duration with precision, model/generation where actually attributable, input/output counts, reported timings and prompt reuse/read where defined | Engine-specific values including expert/cache fractions, MTP draft counts, projection and reasoning recovery counters can live in bounded typed JSON. Do not invent shared IDs or assign an observed configuration to old ring records. |
| Periodic state | Requested/effective concurrency, active/in-flight and queue counts with distinct definitions, context capacity per slot, basic CPU/RAM/GPU/VRAM, source time/observer time | Prefill/decode slot counts only with a complete native report; cache occupancy/parking, disk/PCIe sensors where straightforward and defined. Distinguish sampled observations from request-wide measurements. |
| Observed configuration | Backend/model/build identity, context per slot, effective slots, KV type/residency where supplied; configuration revision and observation time | Bounded native settings for expert allocation, drafting, prefill and conversation-cache settings; hardware inventory only stable useful identifiers/capacities. No arbitrary paths, notes or secrets. Store a new revision only on actual normalized change. |

Use existing S04 tables and views where suitable; keep the relational core
queryable and preserve the v11 review evidence and existing public views.
Prefer a small versioned allowlisted JSON extension (adapter kind and schema
version, attached to the appropriate request/scrape/configuration record)
over proliferating engine-specific relational columns. Do not store raw API
payloads; bound size, nesting and values, preserve zero vs missing vs invalid,
validate types and units. A second synthetic adapter-shaped fixture is enough
to show that the storage contract is not Strata-specific; no real second
adapter or elaborate plugin framework is required. Add an additive migration
if necessary, including safe continuation of an existing marked v11 review
DB, or a documented isolated new-review route retaining the old DB unchanged.
No production or historical DB migration.

Capture requested and forwarded role/sampling overrides only as safe
allowlisted scalar metadata when useful; test the existing forwarding rules
with synthetic HTTP requests. Actual engine-effective per-request settings
are unknown unless explicitly reported; no API monitor, prompts, messages,
tool arguments/results, response text, credentials or free-form payloads.
No changes to routing semantics just to obtain metrics.

### Native coverage: select, do not exhaust

Probe authenticated GET /v1/telemetry once (and /v1/status as needed) against
the installed server; compare with the existing /metrics contract.
[Upstream v0.2.24 field contract](https://github.com/Niko1221/Strata/blob/v0.2.24/docs/TERMINAL_TELEMETRY_FIELDS.md)
describes slots, admission and rate semantics. Prefer the least complex
verified source for each needed fact; avoid duplicate polling/storage or
double-counting. A missing endpoint or field is not an acceptance failure
if represented honestly. Preserve existing bounded deadlines, backoff,
atomic storage, history deduplication and database budget.

Priority native additions, when straightforward: projection (boolean),
reasoning_recoveries (count), reasoning_repeat_coverage (fraction);
conversation_cache.bytes (bytes), refused_total (count), effective KV and
expert allocation, drafting and cache settings; useful slot counts.
Keep nonessential per-slot traces, free-form reasons, detailed hardware
topology, high-resolution history, and duplicate live rates out of scope.
Optional fields such as disk rates and cache event timestamps may be added
only after checking units/scope and with minimal effort.

Expert hit_rate = hits/lookups; pcie_share = offloaded/(lookups+offloaded).
The latter may also include work on another GPU. They are not complements
or bus utilization. A derived local-hit share (1-pcie_share)*hit_rate is
approximate because the source fractions are rounded; only expose if useful
and both inputs are known. Do not make it a gate.

### Live endpoint inventory and source decision (2026-12-03)

Owner supplied an actual authenticated /v1/telemetry response from Speedy:
schema_version=1, source=server-v1, explicit instance.id, boot_time, loaded
model and 131072 context, requested/effective slots 1/1, idle, queued=0.
Occupied slots and batch/stage measurements are unavailable (not zero);
request correlation is reported within Strata, not with Dispatcher IDs.
The 12 recent IDs and totals agree with the earlier /metrics evidence;
recent is a reduced subset, without prompt_read, expert/draft details
or engine configuration. Keep /metrics?requests=all authoritative for
settled request history, configuration, cache and basic hardware; prefer
/v1/telemetry for instance identity, current load/slot counts, queue and
admission counters and the bounded native activity ring. Replace routine
/v1/status polling when telemetry v1 is supported; retain status as a
compatibility fallback for an explicitly unsupported endpoint (404), not
as a way to conceal authentication, schema or transport failures.
Do not require a third routine poll or ingest duplicate recent/totals.
The new endpoint alone does not replace /metrics.

Activity contains the latest 32 events, sequence 17..48 in this snapshot,
covering eight complete request lifecycles out of twelve retained requests.
The upstream v0.2.24 handler explicitly limits the returned ring to 32
([server.py](https://github.com/Niko1221/Strata/blob/v0.2.24/terminal/serve/server.py#L7801-L7820)).
Retain the four useful allowlisted event kinds queued/admitted/first_token/
finished (with validated outcome if supplied), deduplicate by endpoint +
instance.id + sequence, and preserve gaps and incomplete lifecycles.
Use existing event storage if suitable; no full tracing subsystem.
If both relevant events exist in order for the same native request, derive
queue wait and admission-to-first-token; first-to-finish is wall-clock
span, not engine decode time. Use source timestamps and reject negative
intervals; native event timing is not a monotonic local clock. Preserve
raw events independently of immutable completed request rows. Correlate to
native history only on verified native ID and compatible server lifetime
(totals.since observed in both responses); no inferred Dispatcher join.
A sequence gap or missing event means unknown, not zero. No high-frequency
polling or guarantee of complete events. The first observed ring may start
above sequence 1; distinguish initial coverage from later missed events.

Observed example: requests with 388 and 13096 prompt tokens entered the
queue about 0.002161 s apart. The second was admitted when the first
finished; queue wait 2.102887 s, admission-to-first-token 6.134010 s,
queue-to-finish 14.945237 s. This demonstrates overlapping open requests
but sequential admission at parallel=1, not parallel decoding.
The history duration of the second request is 12.8 s, consistent with
admission-to-finish, not its full queue-to-finish time. Do not equate
history start/duration with HTTP ingress/egress.

The native aggregate output counter includes completed and in-flight
generated tokens; keep its source/scope distinct from completed totals.
Derive rates only over valid same-instance intervals and monotonic
counter observations; not a sum of independent per-request rates.
Use normal bounded polling; no new batch-telemetry flags.

Hardware caveat: this idle sample reports devices[0].mem_used about
1.51 GiB (24 GiB total), whereas the earlier /metrics snapshot reported
22.24 GiB. These observations are not simultaneous; cause is unknown.
Do not infer memory release or substitute one value for another. Compare
the two sources during the later short smoke if convenient; retain source
labels and do not expand S05 into GPU-sensor debugging. The live inventory
did not exercise active slots, and does not establish parallel=2 capacity.

### Practical review: a short experiment, not a benchmark campaign

Use Hermes in the existing NemoClaw/OpenShell environment and the two
Dispatcher aliases (sparringpartner/agent) of the same physical model.
The user wants at least 64 Ki total context tokens per agent, including
generation headroom. Verify context per slot rather than assume llama.cpp's
total-context semantics. Review [Strata batching behavior](https://github.com/Niko1221/Strata/blob/v0.2.24/docs/BATCHING.md):
slots can reduce expert-cache VRAM; KV streaming also consumes pinned RAM,
and MTP can differ between solo and batch paths. No claim that two slots
fit or improve throughput until observed on Speedy.

1. At the existing parallel=1 baseline, alternate a small synthetic or
   non-sensitive discussion/task through sparringpartner (thinking) and agent
   (non-thinking). Check effective alias forwarding with a synthetic fixture,
   observable reuse across turns, and basic usability. A thinking-mode or
   role change can alter the rendered prefix: no assumption that it matches.
2. Verify native and Dispatcher evidence independently: DB integrity,
   no duplicate identities across collector restart with existing IDs,
   monotonic request intervals and source/unknown semantics. Run one
   isolated integrated Dispatcher attachment with a distinct listener and
   database only if safe; never start a second inference engine.
3. If the owner chooses and safe memory/rollback checks pass, change only
   parallel to 2 (and context if necessary, explicitly recorded, minimum
   65536 tokens per conversation); use the established external service
   management mechanism, not upstream launch scripts. No automatic changes
   by collector/Dispatcher. Check requested vs effective slots, RAM/VRAM
   headroom and model health; run a short one-active-request control, one
   alternating pair and one genuinely overlapping pair, preferably same
   prompts/settings/cache conditions as baseline. Record TTFT/duration,
   token usage, overlap/queue/slot evidence and approximate aggregate
   output tokens per common wall-clock interval, not sum of per-request
   rates. Context/settings/cache differences must be noted; no benchmark
   speed target or required speedup. Stop on instability, memory pressure,
   fallback to fewer slots or unacceptable responsiveness; restore parallel=1.
   If not safe or not wanted, record the reason and accept parallel=1.
4. Return to real Hermes work. Parallel=2 is a useful option, not a mandatory
   production configuration or S05 merge blocker. No requirement to prove
   a cache-hit rate or performance improvement. No 3/4-slot sweep.

Required acceptance: small contract and backward-compatible storage,
bounded/secure collection, focused automated regressions (including missing
values, epoch reset, dedup, JSON safety and role forwarding), an isolated
integrated attachment, short baseline owner review and documented disposition
of the optional two-slot trial. Exact-head Windows/Ubuntu CI and explicit
owner approval before merge. Extensive benchmarks, independent OS/NVML
collector, comprehensive field capture, high-rate sampling, tuning (including
batch-MTP), real additional engine adapters and visualizations are deferred.
Do not expand S05 merely because upstream offers another field. S06-S10 remain
separate.

## V12 review candidate — Speedy owner acceptance

The refined target above is implemented in schema v12 (code head 1277f15,
[CI 47221298180](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/47221298180),
130 tests on each platform, one Windows skip; PowerShell and ContextCanon
checks passed). The v11 review below is historical, not the current
instructions. CI is synthetic, not proof of actual Speedy or Hermes behavior.

### Implementation decisions and limitations

- `v_backend_native_request_core` is the engine-neutral native request view;
  the existing `v_backend_native_requests` remains compatible. New
  `native_extension_json` values use backend_kind, adapter schema_version
  and explicitly typed allowlisted fields. Strata-specific v11 columns are
  still populated for existing SQL clients (small intentional compatibility
  duplication in new JSON); older rows are not rewritten or backfilled.
  Invalid values become null, absent keys remain absent. No prompt, answer,
  tools, unfiltered payload, log text or credentials.
- Reuse S04 `backend_config_snapshots` and `v_engine_configuration`.
  Each successful source records a normalized observed configuration
  revision only when changed; `backend_native_scrapes.config_snapshot_id`
  references the source-specific revision at observation. /metrics
  contains model/build/KV/cache/drafting and selected hardware inventory;
  /v1/telemetry provides model/context and configured/effective slots.
  Separate observations are not a simultaneous merged configuration and
  not attributed to old requests in the ring. Missing configuration remains
  unknown. No permanent per-request native effective sampling inference.
- Collector polls /metrics?requests=all and /v1/telemetry normally at
  60 seconds (same timeout/size/DB cap/backoff). A 404 switches that
  collector run to /v1/status fallback; auth, schema and transport errors
  remain visible. Native /metrics live and telemetry work/rate observations
  retain distinct names/source scopes; recent/totals from telemetry are not
  inserted a second time as completed request data.
- `backend_native_activity` retains four bounded event kinds, dedup by
  endpoint/backend kind/instance ID/sequence. `activity_gap` counts new
  missing/invalid sequence observations when known; first observed coverage
  can start mid-ring. `v_backend_native_lifecycle` derives only ordered,
  nonnegative pairs; duplicates of the same event kind are ambiguous.
  Native ID+server counter epoch+endpoint/backend kind permit a join to
  native history only when all are known. No join to a proxy request.
- `v_dispatcher_request_intervals`: high-resolution monotonic
  perf_counter intervals and UTC wall-clock endpoints for routed calls;
  overlap counts other *recorded* requests to the same target within the
  same Dispatcher session. It is not peak concurrency, engine slot count
  or a view of direct/bypass traffic; not yet recorded calls are invisible.
  TTFT, duration and interval endpoints use the same high-resolution
  perf_counter clock (legacy starts when routed stream execution begins).
  TTFT measures first response bytes (nonstream attached response
  is read as a whole), not a guaranteed first semantic token; counts come
  from API usage when present, no tokenizer estimates. Forwarded parameters
  retain the existing S04 prepared/forwarded versus observed distinction.
- `v_backend_output_intervals` uses adjacent native completed-plus-in-flight
  output counter samples with a common positive source time interval and
  instance identity; missing/decreasing counters yield NULL. It is an
  interval average, not instantaneous decode speed. No high-rate poll.
- Existing SQLite rows, views and marked review DB are preserved by an
  additive v11->v12 migration. A successful code run is not merge approval.

### 1. Resume the isolated review database

PowerShell 7, separate checkout only. Stop any previous review collector
and close the review DB in DataGrip before optional file backup. Do not
open production or historical DBs with the new build.

```powershell
Set-Location 'C:\Services\AI\Llama_Dispatcher-Test'
git status --short
git fetch origin
git switch feature/13-strata-native-telemetry
git pull --ff-only
uv sync --frozen
if (-not $env:STRATA_NATIVE_KEY) {
    $secure = ConvertTo-SecureString -String (
        (Get-Content -LiteralPath 'C:\Caddy\speedy-api-key.dpapi' -Raw).Trim()
    )
    $env:STRATA_NATIVE_KEY = [System.Net.NetworkCredential]::new('', $secure).Password
}
uv run --frozen python scripts/s05_review_telemetry.py --resume --seconds 90 --interval 30
uv run --frozen python scripts/s05_review_telemetry.py --resume --seconds 45 --interval 30
```

Use the existing valid native key; if the DPAPI file is not usable, use
Read-Host -AsSecureString instead. Resume is restricted to the matching
marked S05 file and supports v11 and current v12. First resume upgrades only
that review DB; second resume checks persistent dedup. No inference or
listener created. With no new traffic, repeated native IDs are not inserted;
new legitimate traffic may add records. Older v11 rows have no new JSON
extension; later new requests carry it. Native events can supplement existing
native history without altering its rows. If no events remain in the native
ring, that is missing evidence rather than failure to infer them.

### 2. Integrated loopback smoke (owner opt-in)

```powershell
./scripts/s03_speedy_smoke.ps1 -Telemetry -Inference
```

Reuse the existing safe S03 one-shot runner. This mode creates a unique
`instances/S05_Integrated_<uuid>/data/metrics.db`, uses loopback port 18001
(or another free -DispatcherPort), a disposable authenticated test client,
and an independent alias policy (agent none, sparringpartner high).
It sends two small synthetic calls per alias (stream/nonstream) through
one test Dispatcher attached to the already running native Strata,
then allows one ordinary collector interval before closing the test job.
No Caddy or productive Dispatcher changes, no second inference engine,
no setting change. Native history can also contain other direct/routed
traffic; do not count it as a test client. Keep the printed integrated DB
path. If the test port still listens, follow the existing warning and
inspect only that owned test listener; do not kill unknown PIDs. Runner
syntax and simulated contracts are verified. Owner ran this on Speedy
on 2026-12-04 local time: both aliases passed all checks, four HTTP 200
real inference calls with verified SQLite proxy audits, test listener
stopped. Both aliases used qwen3.8-flash-next-iq3_s. Streaming durations
0.797 and 1.125 seconds (3 and 38 SSE events, not tokens). The supplied
log confirms the HTTP smoke, not native table contents or actual engine
sampling settings. Follow-up integrated SQL confirmed both native polls,
12 -> 16 native history rows (4 new), sequence coverage 17..64 with no
new gap, unchanged configuration references, twelve lifecycle results
and four completed proxy intervals. The observed 8 ms mixed-clock
inconsistency is corrected in both proxy timing paths; prior rows stay
unchanged. No need to repeat the HTTP smoke if regression CI passes.
Technical review closed per owner 2026-12-04. The final standalone integrity/dedup output and a measured Hermes role-alternation result were not supplied; further operational trials are deferred, not claimed as passed.

### 3. DataGrip review (read-only)

Use the existing marked review DB for native history/restart checks and
the printed new integrated DB for actual proxy measurements.

```sql
PRAGMA user_version;       -- 12
PRAGMA integrity_check;    -- ok
PRAGMA foreign_key_check;  -- no rows

SELECT collected_at,endpoint_path,outcome,instance_id,history_rows,
       new_requests,unidentified_requests,activity_first_seq,
       activity_last_seq,activity_gap,config_snapshot_id
FROM v_backend_native_scrapes ORDER BY id DESC LIMIT 20;

SELECT endpoint,server_epoch,native_request_id,COUNT(*) AS copies
FROM backend_native_requests GROUP BY 1,2,3 HAVING COUNT(*)>1;

SELECT endpoint,backend_kind,instance_id,sequence,COUNT(*) AS copies
FROM backend_native_activity GROUP BY 1,2,3,4 HAVING COUNT(*)>1;

SELECT native_request_id,queue_wait_s,admission_to_first_token_s,
       first_token_to_finish_s,queue_to_finish_s,native_history_row_id
FROM v_backend_native_lifecycle ORDER BY queued_epoch DESC LIMIT 12;

SELECT snapshot_id,source,collected_at,config_json FROM v_engine_configuration
WHERE stage='engine_observed' ORDER BY snapshot_id DESC LIMIT 8;

SELECT backend_kind,native_request_id,prompt_total,prompt_read,reused,output_tokens,
       native_extension_json FROM v_backend_native_request_core
ORDER BY observation_id DESC LIMIT 12;

-- Integrated review DB: only actual routed requests have proxy identity.
SELECT client_model,target_model,client_id,observed_interval_s,
       overlapping_recorded_requests,prompt_tokens,completion_tokens,ttft,outcome
FROM v_dispatcher_request_intervals ORDER BY request_id DESC LIMIT 12;

SELECT client_model,forwarded_params_json,engine_observed_params_json
FROM v_engine_requests ORDER BY request_id DESC LIMIT 8;
```

The standalone DB has no Dispatcher intervals; that is intentional.
Review gaps and unknowns, not just row count; no duplicate identities.
In the integrated DB expect successful test-client audit rows for both
aliases and native scrapes; do not require exact native-to-proxy join.
These queries remain available for optional later observation. The owner decided the existing evidence is sufficient. No further synthetic or live test is a merge gate; parallel=1 remains the operating reference. Role-alternation/cache measurements and the optional parallel=2 trial may be pursued later if justified.
No production migration; rollback is to the untouched installation/DB,
never downgrade v12 in place. The 512 MiB cap remains a safety limit,
not a promise of six months retention; S06 will address backup/retention.

## Technical review closure — 2026-12-04

Owner considers the existing results sufficient and requests S05 closure.
The actual integrated HTTP and SQL results are documented above. Final
timing correction head `5088eea762c40eb140c7494c5bc7a52261e4cd5d`
passed [CI 47227751120](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/47227751120)
on Windows and Ubuntu. Standalone resume was reported successful; its final
integrity/dedup query output and the longer Hermes task's measurements were
not provided. Automated v11 migration, cross-session dedup, integrity and
mock HTTP checks remain the evidence for those paths. Do not claim a
separate completed live restart experiment or cache/parallel=2 benchmark.

No further owner trial required for S05. Keep current parallel=1, model
and engine settings. Real cache/role alternation and optional two-slot
qualification are operational follow-ups, not acceptance conditions.
The unrelated NemoClaw host-lock problem and new release are outside S05.

Owner accepted schema v12 and the Strata integration on Speedy. PR #40 was squash-merged as `384e3fa`; #13 is closed. Parallel 1 remains the reference. The [two-slot workload](https://github.com/SomeSunlight/Llama_Dispatcher/pull/40#issuecomment-7426857234) and [corrected scrape export](https://github.com/SomeSunlight/Llama_Dispatcher/pull/40#issuecomment-7426999724) complete the evidence. Inference integrity is tracked independently in #41. Preserve the isolated review DBs. S06 precedes any productive cut-over.

## Existing v11 source contract and evidence (historical implementation)

Source inspection (not an experiment on Speedy): upstream Niko1221/Strata
[server.py, commit 03bb4f4](https://github.com/Niko1221/Strata/blob/03bb4f48bad58361bd44a3a5b360fa20ab0de6a8/terminal/serve/server.py#L5540-L5604),
[request settlement](https://github.com/Niko1221/Strata/blob/03bb4f48bad58361bd44a3a5b360fa20ab0de6a8/terminal/serve/server.py#L6782-L6840),
[HTTP routes](https://github.com/Niko1221/Strata/blob/03bb4f48bad58361bd44a3a5b360fa20ab0de6a8/terminal/serve/server.py#L7741-L7770),
[hardware sampler](https://github.com/Niko1221/Strata/blob/03bb4f48bad58361bd44a3a5b360fa20ab0de6a8/terminal/serve/telemetry.py#L1784-L1878)
and [conversation cache](https://github.com/Niko1221/Strata/blob/03bb4f48bad58361bd44a3a5b360fa20ab0de6a8/terminal/serve/server_parts/engines.py#L402-L414).
This was the pre-review source contract; owner live evidence and revised scope are recorded above.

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

## Existing v11 storage and operation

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

## Existing v11 Speedy review — PowerShell, existing Strata running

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
While it runs, use your existing productive Hermes sessions normally;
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
client reconfiguration, original data or secret. See the refined acceptance
above for the remaining verification; no invented end-to-end correlation. Synthetic unit tests are not native experiments.

## Automated evidence

Initial run 46921005602: Ubuntu passed (including ContextCanon), Windows
failed one isolated-path test because a trusted Windows TEMP root could have
an 8.3 alias. The fix canonicalizes the trusted root before checking every
child for symbolic links/junctions and redirection. Exact code head a45c11f
[run 46921399786](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46921399786):
Ubuntu and Windows green, 123 tests on each (one Windows platform skip).
No drift in generated ContextCanon outputs. No real Strata requests were made
by CI. Final documentation checkpoint verification belongs to PR #40.
