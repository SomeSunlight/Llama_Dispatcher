# STATE — Llama Dispatcher (2026-12-07)

## Active work — local runtime and remote inventory

[Dispatcher #49](https://github.com/SomeSunlight/Llama_Dispatcher/issues/49) and [AIW #100](https://github.com/SomeSunlight/ai-workstation/issues/100) continue on `feature/47-inference-launches` in [Dispatcher #48](https://github.com/SomeSunlight/Llama_Dispatcher/pull/48) and [AIW #99](https://github.com/SomeSunlight/ai-workstation/pull/99). Starting review heads were b06f736 and 14381fb. Check PLAN first. Never reset a newer review head to these starting revisions.

The private inventory was received and reconciled. Do not request another report or commit host data.
The observed native engine matched the snapshot. Its executable comes from native JSON.
Terminal, data and model paths can be initialized once in Dispatcher via AIW menu 6.
The owner corrected the llama.cpp example path after the inventory. Its receipt and files
are unverified until checked locally. Only the operator can accept a receipt-free build.
Local acceptance never overrides invalid receipts or changes the Strata maintenance gate.

The launch menu displays the instance supplied by AIW. Press a in a preview for parameters specific to the selected launch, or a in the list to choose a launch type. Existing filenames and the handoff contract remain unchanged.

Resume with the paired PR checks and operator acceptance on the existing Windows host.
Use menu 6 for paths and menu 5 to create or edit launches. In Run and monitor,
L selects a launch, S saves the tested running version without restarting and D restores it.
Normal startup keeps the current selection. Strata help supports the Terminal Python entry
point and the installed CLI. The optional lookup stays inside the menu on failure. Check existing clients
through Caddy and restore the original host before reverting Git revisions. No host changes,
new local approvals, GPU runs or automatic merges occurred in the development sandbox.

## Review candidate #47

Based on main d172d0b including #46. See [saved launches](docs/saved-launches.md). Offline checks only. Superseded by the local runtime work above.

> **Current accepted baseline and next gate.** This file is a concise operational snapshot, not a replacement for [PLAN.md](PLAN.md), [CONTEXT.md](CONTEXT.md) or the separately versioned instance configuration. Only accepted facts go here; future intentions are identified explicitly.

## Accepted S08 production baseline

On 2026-12-07 the owner verified the Speedy cut-over and merged [Speedy_Win #4](https://github.com/SomeSunlight/Llama_Dispatcher_Speedy_Win/pull/4) as `a96ccd1` and [Dispatcher #44](https://github.com/SomeSunlight/Llama_Dispatcher/pull/44) as `4f84d07`. [Issue #16](https://github.com/SomeSunlight/Llama_Dispatcher/issues/16) is closed. The reviewed ensemble and profiles supply both aliases and generate the attach configuration. AIW/Process Compose owns the Strata service. The Dispatcher verified the listener and model readiness at attach. The [operator procedure](docs/S08-speedy-handoff.md) preserves the S03 rollback inputs and separate histories.

| Evidence on Speedy | Owner observation |
| --- | --- |
| Dispatcher request provenance | Hermes in NemoClaw/OpenShell used `sparringpartner`. Omitted reasoning effort forwarded `medium`. Request 411 supplied and forwarded `none`. Both Open WebUIs used `agent` and forwarded its default `none` (WSL 417–420, Windows 421–424). All returned HTTP 200. |
| Native Strata telemetry | For the session serving request 424, Strata reported `qwen3.8-flash-next-iq3_s`, 131072 context tokens and one requested and effective slot at 22:22:09 UTC. Per-request reasoning effort was verified at the forwarding layer only. |
| Caddy routes | Public `/v1/models` returned 401 with missing and invalid credentials. Each of the three application keys returned 200 and both aliases. The protected direct `/strata/v1/models` fallback returned the native model. |

## Earlier accepted milestones

- [PR #32](https://github.com/SomeSunlight/Llama_Dispatcher/pull/32) was owner squash-merged into main as `19296a09ff6904c47f4066e87eb516cee23d9abe` on 2026-12-02; #35 closed. [Exact review head CI](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46884394744) passed Windows and Ubuntu. The original diverged branch remains at `recovery/pr-32-pre-rebuild-7c66f71`. Owner reports successful preview and apply in a separate test checkout, matching Git HEAD, clean status and SQLite integrity `ok`, `user_version=8`. This is a staged historical copy, not a productive cut-over; preserve the separate source and S03 histories.

- [PR #38](https://github.com/SomeSunlight/Llama_Dispatcher/pull/38) owner squash-merged as `ee81597f9f8ab16c67d1953940e21318f74f1d4e` on 2026-12-02; #12 closed. S04 schema v10 and engine-neutral provenance are accepted in the repository; see [S04 provenance, seven unified views and offline migration](docs/S04-provenance.md). [Exact review head `28df233` CI](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46910643893) passed both platforms. Owner reports successful offline copy migration on Speedy, old tables and query results accessible in DataGrip, new tables empty as intended. No independent review of the local console output or row contents; the migration utility performs automated comparison. No productive migration or live native telemetry acceptance is claimed.

- Owner accepted schema v12 and the Strata integration on Speedy. PR #40 was squash-merged as `384e3fa`; #13 is closed. Parallel 1 remains the reference. The [two-slot workload](https://github.com/SomeSunlight/Llama_Dispatcher/pull/40#issuecomment-7426857234) and [corrected scrape export](https://github.com/SomeSunlight/Llama_Dispatcher/pull/40#issuecomment-7426999724) complete the evidence. Inference integrity is tracked independently in #41.

## Open plan, without new architecture

1. The next independent roadmap items are [S09 #17](https://github.com/SomeSunlight/Llama_Dispatcher/issues/17) native Strata config/calibration handoff → [S10 #18](https://github.com/SomeSunlight/Llama_Dispatcher/issues/18) heterogeneous aliases/engines.
2. **After the original roadmap stabilizes:** standalone approval-gated Strata updater [AIW #87](https://github.com/SomeSunlight/ai-workstation/issues/87); then [AIW #88](https://github.com/SomeSunlight/ai-workstation/issues/88) isolated Swift 1.5 evaluation. Published Strata supports Swift 1.5 as a separate **GGUF family**; the ~310 MB `nchapman` PEFT BF16 LoRA is *not verified* as loadable into the current quantized Qwen IQ3_S pack. Do not assume improved decoding tokens/s; the documented Swift advantage is fewer reasoning tokens / lower answer latency, subject to local A/B evaluation.

## S07 Speedy review complete (2026-12-05)

The [S07 owner procedure](docs/S07-launch-plan.md) compiles the staged instance into a single native service and two logical aliases. The new plan retains the installed setup-generated Strata options by file reference and digest. The review checks the installed terminal, resources, generated attach projection and AIW declaration offline. The running host, effective capabilities and final Services cut-over remain owner gates.

The first Speedy review stopped at the MTP path check. The compiler and its fixture incorrectly treated Qwen Flash-Next's native runtime directory as a regular file. The corrected check accepts the setup directory and leaves drafter selection to Strata.

The owner completed the [offline review](docs/S07-launch-plan.md) on code head `9455e8c`. Both artifacts reproduced. The installed S03 endpoint and both role policies matched. The compiler identified terminal 0.2.24, a configured context of 131072 tokens and the required vision resources. The sole review item was `--parallel (AIW: 2, plan: 1)`. The owner confirmed this expected difference between the two-slot trial and the one-slot reference. These values describe the two startup declarations. Effective slots in the running engine were outside the offline review.

Local Linux verification discovered 157 tests, with 156 passing and one PowerShell-only skip. Fourteen S07 tests cover the golden contract, installed-layout fixtures, precedence, artifact and version errors, legacy compatibility, secret exclusion, deterministic snapshots, source drift and the owner runner. Exact-head CI is recorded in the review PR.

## Accepted S06 backup and isolated history review

Owner squash-merged [PR #42](https://github.com/SomeSunlight/Llama_Dispatcher/pull/42) at `5a7a198`. Issue #14 closed. Owner confirmed the private ZIP and restored November Strata history and inspected July llama.cpp proxy/server observations in the combined trial. These are different measurement layers. [Final CI](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/47501257546) passed on Windows and Ubuntu. The productive DB remains a separately gated cut-over under the Services checkout.

### S06 verification checkpoint

Local Linux/Python 3.12.16: 139 tests discovered, 138 passed, one PowerShell-only skip. Focused S06 coverage includes two synchronized WAL writers, v8/v12 row-by-row recovery and isolated queries, corruption and space/timeout failure, scoped pruning and cloned numeric SQL export. On [CI at `92530a2`](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/47449641158), all 139 tests passed on Ubuntu and 138 passed with one platform skip on Windows. The actual PowerShell entry point passed on both. Ubuntu then identified stale generated copies of the README and operator guide. The pinned ContextCanon compiler rebuilt the affected package and checked all nodes. The review PR records final-head CI and the separate owner workload gate.

Combined-history extension verified locally on Linux: 143 tests discovered, 142 passed, one PowerShell-only skip. The trial tests cover v8 and v9/v12, the three repository pre-instance DB layouts, a previous Stage copy, cross-source ID collisions, FK remapping and conflict refusal. The updated PR records exact-head Windows and Ubuntu checks.

## Historical S05 review checkpoints (superseded by acceptance above)

- Working branch `feature/13-strata-native-telemetry` starts at accepted main `9b3ede3`. S05 adds v11 native scrape/request identity and uses S04 metric samples; native requests remain separate from authenticated Dispatcher requests. See [S05 telemetry and isolated review](docs/S05-strata-telemetry.md). At that initial code checkpoint, Speedy live evidence was not yet available. Code head `a45c11f` passed both Windows and Ubuntu ([run 46921399786](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46921399786)); 123 tests each, one platform skip on Windows; ContextCanon build/check and no drift passed. [Review PR #40](https://github.com/SomeSunlight/Llama_Dispatcher/pull/40) includes the isolated PowerShell review and SQL queries. Exact docs-checkpoint CI will be reported in the PR. Owner live acceptance remains open; no productive migration or merge.

### S05 refined scope (2026-12-03; owner direction recorded)

- [Issue #13](https://github.com/SomeSunlight/Llama_Dispatcher/issues/13#issuecomment-7389812312) and [S05 specification](docs/S05-strata-telemetry.md) now define a small engine-neutral measurement contract with bounded native JSON extensions, independent Dispatcher request/overlap observations, useful configuration and load context, and explicitly unknown internal metrics. The v11 checkpoint was superseded by the additive v12 review candidate below.
- Owner evidence: old Strata 0.1.44.1 exposed metrics but no native request IDs; after the separate successful Strata update, engine 0.1.72 reported 12 stored native requests and no duplicate identities. Native /metrics inventory is available; upstream v0.2.24 is the reference examined, installed server release not independently verified by that inventory. Live restart-dedup with IDs, active slot coverage, real role forwarding and integrated attachment remain unverified; idle /v1/telemetry inventory is recorded below. Review database stays isolated at instances/S05_Speedy/data/metrics.s05-review.db.
- Owner's priority is real Hermes work, not engine tuning. Keep parallel=1 as the reference; alternate sparringpartner and agent, then optionally try parallel=2 with at least 64 Ki total context per conversation, a short controlled overlap/alternation smoke and safe rollback. Retain parallel=1 if unsafe or unhelpful. No exhaustive benchmarks, extra engine, independent hardware collector, high-rate tracing or performance targets in S05.
- Native endpoint inventory completed on Speedy: /v1/telemetry schema v1, server-v1, explicit instance identity, effective/requested slots 1/1, matching recent native IDs and 32 activity events (seq 17..48). Eight complete lifecycles; one observed queued overlap proves sequential admission under parallel=1. Retain /metrics plus /v1/telemetry, status compatibility fallback only. A non-simultaneous GPU-memory reading differs from earlier /metrics; keep source and scope explicit. No active-slot qualification or native-to-proxy identity proven. See [S05 source decision](docs/S05-strata-telemetry.md#live-endpoint-inventory-and-source-decision-2026-12-03).
### S05 v12 implementation review candidate (2026-12-03)

- Implemented narrow v12 contract on PR #40: generic native request view and bounded typed/versioned JSON, S04 observed configuration revisions linked to scrape (separate source-specific snapshots, not historical request attribution), telemetry-v1 identity/activity with bounded dedup/gap evidence, legacy status fallback on HTTP 404 only, independent Dispatcher high-resolution request intervals and same-session/target overlap view. Existing v11 request rows and views are retained. No content capture, guessed proxy/native joins, automatic config changes or new engine control.
- Exact code head `1277f156e195b7804feccd2ca90427fb66686e98`, [CI 47221298180](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/47221298180): both Windows and Ubuntu green, 130 tests each, one Windows platform skip; Windows PowerShell and Ubuntu ContextCanon checks pass. Tests are synthetic; no real engine was contacted by CI. Docs checkpoint CI is a separate exact-head gate.
- Next owner step: [v12 isolated review](docs/S05-strata-telemetry.md#v12-review-candidate--speedy-owner-acceptance). Resume the existing marked S05 review database twice; compare IDs/event counts, query v12 views, then run the existing one-shot Windows runner with the opt-in `-Telemetry -Inference` mode (unique S05 instance, loopback port 18001, two role aliases on the same existing Strata). Real Hermes baseline at parallel=1 and optional parallel=2 trial remain owner gates. No production settings/DB changes or merge; S06–S10 separately gated.

### S05 owner integrated smoke checkpoint (2026-12-04)

- Owner reports the procedure worked. Actual `llama_dispatcher_05.log` confirms four real HTTP 200 inference calls through the isolated loopback Dispatcher on port 18001, both aliases remapped to qwen3.8-flash-next-iq3_s; each alias has two verified SQLite audit rows, stream and nonstream. Auth rejection, redacted preview, configured policy preview and native-control denial pass. Streaming durations 0.797 s (agent) and 1.125 s (sparringpartner) with 3 and 38 SSE data events respectively, not token counts or comparable benchmarks. Test listener stopped; runner reports Strata and Caddy were not managed.
- Test DB: `instances/S05_Integrated_23f92f8ce23a4fda9b00dc06ed71d61b/data/metrics.db`. Log does not include actual v12 native-table/interval SQL results or standalone resume output; do not mark those checks complete on HTTP evidence alone. Next: small read-only DB check, then real Hermes role alternation and optional two-slot disposition. No additional inference smoke needed merely to repeat this HTTP test.
- Previous exact head `be7e0b6f9c85b644bc8e758f9be8f6a1aef783e3` [CI run 47221853689](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/47221853689) completed successfully. This evidence checkpoint changes docs only; exact-head merge gate remains pending.

### S05 integrated database evidence (2026-12-04)

- Owner log `llama_dispatcher_06.log`: both endpoints succeeded on two polls. /metrics history 12 then 16, exactly 4 new on second poll. Same instance identity and activity seq 17..48 then 33..64, gap zero. Configuration references 2 and 3 unchanged within each source. Twelve lifecycle results, four complete proxy interval rows with zero recorded overlaps. A prior native request shows 2.103 s queue wait; one recent native request shows 21.093 s admission-to-first-token and 0.057 s first-to-finish. One proxy agent request took 21.851 s for two output tokens; cause unknown, no inferred native/proxy join. Two roles report 21 vs 61 prompt tokens for the synthetic request, not proof of an identical or differing prefix.
- Corrected the observed 8 ms TTFT > observed_interval_s inconsistency by using perf_counter exclusively for both proxy timing paths (legacy starts at routed stream execution). Preserve first-byte/nonstream response definition and prior rows; no schema change. Regression assertions verify duration equals interval and TTFT within it. CI on new head required. Previous exact head 22e6741 [CI 47226607081](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/47226607081) green.
- Remaining owner evidence: standalone DB version/integrity/restart dedup, short real Hermes alternation and optional parallel=2 disposition; no need to repeat integrated HTTP smoke. No production changes or merge.

### S05 technical review closure (2026-12-04)

- Owner considers the existing data sufficient and requests closing S05, without pursuing the unrelated NemoClaw lock or upgrading Hermes now. Integrated HTTP and SQL evidence above plus automated migration/restart-dedup and regression tests are sufficient for this review. The clock correction code head `5088eea762c40eb140c7494c5bc7a52261e4cd5d` passed [CI 47227751120](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/47227751120) on both platforms.
- Explicit limitations: standalone resume success was reported, but final standalone integrity/dedup SQL output and the longer Hermes workload's telemetry were not provided. Owner did execute a real Hermes task; no measured cache/role-alternation result or parallel=2 qualification is claimed. Do not demand repeated smoke tests or treat unmeasured values as measured. Retain parallel=1; later workload observation and optional parallel=2 experiment are not S05 merge gates.
- Owner accepted schema v12 and the Strata integration on Speedy. PR #40 was squash-merged as `384e3fa`; #13 is closed. Parallel 1 remains the reference. The [two-slot workload](https://github.com/SomeSunlight/Llama_Dispatcher/pull/40#issuecomment-7426857234) and [corrected scrape export](https://github.com/SomeSunlight/Llama_Dispatcher/pull/40#issuecomment-7426999724) complete the evidence. Inference integrity is tracked independently in #41.
