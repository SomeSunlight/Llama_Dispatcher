## [Dispatcher #49](https://github.com/SomeSunlight/Llama_Dispatcher/issues/49) and [AIW #100](https://github.com/SomeSunlight/ai-workstation/issues/100) — local runtime and remote inventory

Supersedes the automatic ensemble copy in #47. Fast Track CLOSED at the paired offline review candidate. Check final CI on both PRs. Owner approved local acceptance for receipt-free llama.cpp builds. No live activation, host approval or merge.

- [x] Open both issues and record the recovery boundary in both repositories before implementation.
- [x] Check the inventory contract against the S07 plan and the installed instance layout.
- [x] Resolve named llama.cpp builds and create reference-only launches, including managed projection without rewriting sources.
- [x] Document installation and verify both implementation heads. Record remaining operator gates.
- [x] Reconcile inventory. Terminal, native config and engine have separate roots. The requested build was outside the scan. No host qualification inferred.
- [x] Implement named Strata roots, corrected build discovery and explicit private acceptance for receipt-free builds.
- [x] Cover drift, cancellation, precedence and legacy behavior. Document the paired handoff.
- [x] #49 Separate parameter help by launch type, show the selected instance and suggest distinct filenames. Test the menu and update the guide.
- [x] Paired follow-up #49 / AIW #100. Support the installed Strata help entry point, choose launches from Run and save a tested running selection. Cover cancellation and recovery.
- [ ] Operator only after CI and review. Check the configured build, exercise the existing clients and verify recovery.


Resume from the first unchecked item after inspecting current PR heads. Reuse existing branches and issues, preserve private files, and never regenerate a successful inventory solely because the session restarted.

## [Dispatcher #47](https://github.com/SomeSunlight/Llama_Dispatcher/issues/47) — saved inference launches

Fast Track CLOSED at the offline review candidate. CI tracked on linked PRs. No production activation.

- [x] Implement and test shared launch resolution and supervised integration in the respective owning layer.
- [x] Document operator flow and verify offline recovery.
- [x] Verify the reviewed handoff before restart and exercise default recall and drift rejection.
- [x] Simplify the first launch on an existing host and document return to the original declaration. No second installation.
- [x] List each inference action separately and verify the menu output.
- [x] Make first use explicit in menu 5, show a compact preview, and test the operator journey.
- [ ] Owner runs both PRs on the existing host during a service interruption and reviews the result.

## #41 — [Inference integrity probe](https://github.com/SomeSunlight/Llama_Dispatcher/issues/41)

Independent opt-in operator tool; no changes to Dispatcher core, instances, runtime policy, database or supervisor. Use existing HTTP helpers and existing PyYAML dependency. Test definitions describe intent; local endpoint selection and sampling are explicit. All payloads synthetic; reports private. Separate manual upstream installer in the existing numbered server layout; never activate or replace production binaries.

- [x] Read applicable Context, accepted S08 baseline, Issue #41, existing smoke helpers and external benchmark research.
- [x] Implement a small declarative suite and repeatable runner (exact copy, round trip, mapping, Logseq structure, multilingual checks); reuse benchmark fixtures where feasible.
- [x] Add focused offline test code, operator instructions and numbered Windows installation helper; execution/CI remains the next gate.
- [x] Owner refinement: separate explicitly attributed EXECUTE fixtures; add optional sustained workload with long prompts/answers, configurable repetitions and token-volume reporting.
- [x] Speedy feedback: add a bounded diagnostic profile for short A/B iterations, stop after a few failures, show progress for every request and retain partial summaries on interruption. Keep sustained mode explicitly opt-in.
- [x] Speedy diagnostic completed: 7 exact passes, 2 unscored prose checks without script alerts, 4,882 reported tokens in 26 seconds. Add red console failures with plain-text fallback and focused test.
- [x] Speedy A/B: native engine startup log confirms deterministic mode for B, with PCIe fraction 1.00; both runs failed Dutch reversal. Loaded experimental speed projection is a new confounder. Add explicit per-request Strata on/off override, record requested value in manifest, test payload and document controlled comparison without production changes.
- [x] Record the 2026-12-09/10 Speedy, Open WebUI and Featherless findings; add exact railway article prompt as an opt-in reference case with sufficient token budget and script-alert tests. Keep original synthetic workload unchanged. Document next controlled comparison.
- [x] Update Issue #41 with checkpoint and reference link.
- [ ] Run focused offline tests and inspect CI; validate installer on Speedy before relying on it.
- [ ] Owner review and live Speedy measurements; compare effective settings and GGUF provenance before drawing conclusions.
- [ ] Exact-head complete CI and owner-approved merge; reconcile accepted baseline.

## S08 — [Speedy AIW handoff #16](https://github.com/SomeSunlight/Llama_Dispatcher/issues/16)

- [x] Close the S07 merge checkpoint and inspect AIW's native host, integrity and readiness paths.
- [x] Prepare the versioned Speedy policy, verified handoff and attached-session provenance.
- [x] Exercise refusal, detach, client precedence and rollback with isolated fixtures.
- [x] Prepare the Windows/Ubuntu review candidate and [Speedy owner procedure](docs/S08-speedy-handoff.md). Track exact-head CI in [PR #44](https://github.com/SomeSunlight/Llama_Dispatcher/pull/44).
- [x] Correct the owner-reported S02 preflight for Hermes through NemoClaw/OpenShell, keep both WebUI identities and test default/override verification.
- [x] Let the owner finish independent read-only recovery checks with a pending S02 selection or policy. Keep staging gated and cover the reported passthrough case.
- [x] The owner accepted the production cut-over after verifying the receipt, three S02 clients, SQL provenance, native telemetry and the direct Caddy fallback. On 2026-12-07 the owner merged Speedy_Win #4 (`a96ccd1`) followed by Dispatcher #44 (`4f84d07`). Issue #16 is closed.

## S07 — [deterministic native LaunchPlan #15](https://github.com/SomeSunlight/Llama_Dispatcher/issues/15)

- [x] Close S06 baseline and inspect the ownership contract, current role policies and native server entry point.
- [x] Compile versioned instance, engine, profile and ensemble inputs into a validated single-service plan and S03 attach projection. Keep the historical llama.cpp ensemble distinct.
- [x] Verify deterministic preview, protected snapshots, source drift, version/capability checks, private-field exclusion and compatibility. Prepare the [offline Speedy review](docs/S07-launch-plan.md).
- [x] Correct and regression-test the native Qwen MTP directory check reported by the owner.
- [x] Record the successful Speedy snapshot and S03 match. Report known mismatched AIW startup options by name and side with private values withheld.
- [x] Make Speedy's Parallel 1 reference explicit and compare it with the AIW slot request, including the prior Parallel 2 trial.
- [x] Owner completed the offline Speedy review on code head `9455e8c`. The sole difference was the AIW trial requesting two slots and the reference plan requesting one.
- [x] Owner squash-merged [PR #43](https://github.com/SomeSunlight/Llama_Dispatcher/pull/43) as `6180c6a`. Issue #15 closed.

## S06 accepted block — [verified per-instance backup and restore #14](https://github.com/SomeSunlight/Llama_Dispatcher/issues/14)

- [x] Reconcile accepted S05 baseline and review existing instance, migration and staging paths.
- [x] Implement online snapshot, provenance, isolated restore drill and explicit retention.
- [x] Provide opt-in, reviewed, bounded Git snapshot publication separate from private recovery files.
- [x] Exercise active writers, legacy and v12 recovery, failure and privacy boundaries. Document CI and one-command Speedy review.
- [x] Owner verified the single-source ZIP and restored the recent Strata history on Speedy.
- [x] Build the owner-requested additive trial from historical Speedy_Win and S03 Stage snapshots, retain pre-instance files with provenance, and publish [English review instructions](docs/S06-combined-history-review.md).
- [x] Owner inspected the combined trial on Speedy and squash-merged [PR #42](https://github.com/SomeSunlight/Llama_Dispatcher/pull/42) as `5a7a198`. Issue #14 closed. The July proxy/server pairs are distinct observations. Final production catch-up and cut-over under the Services checkout require separate approval.

## Active continuation — original S04–S10 plan, 2026-12-02 ([#34](https://github.com/SomeSunlight/Llama_Dispatcher/issues/34))

**Decision:** Finish the original [multi-engine architecture epic #8](https://github.com/SomeSunlight/Llama_Dispatcher/issues/8) in its accepted gates, rather than replacing it with a new plan. Current `main` already contains S03 multi-client/dual-role [PR #30](https://github.com/SomeSunlight/Llama_Dispatcher/pull/30) (squash-merged 2026-11-07); matching AIW native-host [PR #45](https://github.com/SomeSunlight/ai-workstation/pull/45) and later security [PR #54](https://github.com/SomeSunlight/ai-workstation/pull/54) are merged. The owner reports both Windows working checkouts are clean `main` and uses the existing Strata + Dispatcher + Goose stack regularly; this documentation change did **not** inspect the host's running process revision. Previous sections below are **historical review checkpoints**, not still-open merge requests.

### Current boundaries and non-negotiable invariants

- **Accepted and useful:** one externally managed native Strata on Speedy; AIW/Process Compose owns the OS process; Dispatcher attaches without starting/killing Strata; Caddy HTTPS + three separate S02 client identities; `sparringpartner` and `agent` aliases on the same native model, with policy `default` applying distinct request defaults; S03 proxy requests have SQLite evidence.
- **Still provisional:** S03's private `-RoleAliasesFile` is the current *editable* role source; `strata-attach.json` is **generated** by the launcher at start and must not be hand-edited. This is not the historical `Speedy_Win` engine/profile/ensemble hierarchy and does not provide full launch/config/run provenance. The old `3090.yaml` has four aliases, two pointing to different Gemma/llama.cpp profiles. Never silently map all to the one current Strata/Qwen model.
- **Single owner per concern:** versioned Dispatcher instance owns models/profiles/ensembles, per-role request policy and their precedence; S07 compiles this declarative intent into a deterministic, *secret-free* LaunchPlan; AIW applies process/lifecycle decisions only; Strata owns native packaging/calibration/executable interpretation. The S03 private role JSON should ultimately be generated/read-only compatibility output, **not a second independent policy source**.
- **Measurability:** keep per-client request → alias → declared/resolved defaults → client overrides → effective outgoing HTTP parameters → engine-observed parameters separate. For an attached engine, unknown start time, physical engine interpretation and unavailable `run_id` remain explicitly **unknown/NULL**, not fabricated.
- Preserve existing private keys, Caddy fallback, pinned runtime executables, old `Speedy_Win` and S03 Stage SQLite, stable machine GUID and recovery path. No automatic install, model download, background migration, re-calibration, second inference server or merge while preparing this plan.

### Finish the original gates, in sequence (independently reviewed)

- [x] **S01–S03 accepted baseline:** backend abstraction, S02 client policy, Strata attach and dual aliases; accepted PR #30 and AIW #45. The working S03 bridge remains the rollback.
- [x] **Preparation [#35](https://github.com/SomeSunlight/Llama_Dispatcher/issues/35), [PR #32](https://github.com/SomeSunlight/Llama_Dispatcher/pull/32):** staging-only rebuild accepted and owner squash-merged as `19296a0` on 2026-12-02; #35 closed. Original ancestry retained on recovery branch. Owner reports successful dry-run, apply in separate test checkout, matching instance Git HEAD and clean status, SQLite integrity `ok` and historical schema version 8. No productive cut-over or database reconciliation.
- [x] **S04 [#12](https://github.com/SomeSunlight/Llama_Dispatcher/issues/12):** additive engine-neutral lifecycle/provenance schema and stable joins for declared vs generated vs forwarded vs observed configuration. Preserve existing rows, record unknown engine facts honestly; simple DataGrip-readable views. Owner accepted and squash-merged [PR #38](https://github.com/SomeSunlight/Llama_Dispatcher/pull/38) as `ee81597` on 2026-12-02; #12 closed.
- [x] **S05 [#13](https://github.com/SomeSunlight/Llama_Dispatcher/issues/13):** small engine-neutral measurement contract with bounded Strata-native observation, explicit provenance/load context and safe native extensions; see refinement block. Do not expose native control endpoints or persist prompts/secrets.
- [x] **S06 [#14](https://github.com/SomeSunlight/Llama_Dispatcher/issues/14):** consistent SQLite backups and optional Git snapshot publication, with restoration tests. Preserve both histories for a later separately reviewed additive reconciliation. Never copy a raw live DB over the existing one.
- [x] **S07 [#15](https://github.com/SomeSunlight/Llama_Dispatcher/issues/15):** engine-aware compile-only `LaunchPlan v1` from versioned instance model/engine/profile/ensemble plus host-local roots. Retain one canonical editable home for every parameter, deterministic precedence, visible resolved preview/diff with file/version/hash references; preserve unknown Strata-native keys or reject incompatible options without pretending llama.cpp flags are equivalent. No start/stop/download, no internal supervisor. The current role bridge becomes generated output, not editable policy duplication.
- [x] **S08 [#16](https://github.com/SomeSunlight/Llama_Dispatcher/issues/16):** after S04–S07, owner-controlled cut-over from current S03 Stage to the selected versioned ensemble via the *single* AIW supervisor. Preview plan and snapshot first, keep original Strata and fallback, authenticate three clients, verify laptop Hermes (NemoClaw/OpenShell) + both WebUIs, no concurrent second llama.cpp; correct engine/process receipts and request/parameter history. **Set `sparringpartner.reasoning_effort: medium` during this cut-over**, leaving agent's focused non-thinking policy intact. Observe actual Strata behavior and recorded effective outgoing value; `default` policy permits explicit client overrides.
- [ ] **S09 [#17](https://github.com/SomeSunlight/Llama_Dispatcher/issues/17):** opt-in native Strata calibration/config observation and external-manager handoff. Strata alone owns native setup and calibration; no implicit file manipulation.
- [ ] **S10 [#18](https://github.com/SomeSunlight/Llama_Dispatcher/issues/18):** heterogeneous attached engines and aliases, with resource/admission checks and explicit errors; no hidden second model or duplicate OS supervisor.
- [ ] **Then, separately deferred:** independent approval-gated Strata [version/model updater (AIW #87)](https://github.com/SomeSunlight/ai-workstation/issues/87), followed by the isolated [Swift 1.5 GGUF versus compact PEFT-LoRA investigation (AIW #88)](https://github.com/SomeSunlight/ai-workstation/issues/88). Neither is a prerequisite to the working cut-over; no speed/quality guarantee is inferred from practitioner reports.

### #35 — isolated legacy staging review block

- [x] Inspect accepted main and historical PR comparison; preserve old PR head `7c66f7116892a6f574197213c65a7acea4d3c566` on `recovery/pr-32-pre-rebuild-7c66f71`.
- [x] Rebuild on accepted main `62b88c5`, retaining only offline staging utility, focused tests, operator guide and this recovery checkpoint; no S03 changes. Windows/Ubuntu CI and owner preview remain separate gates.
- [x] Verify staging candidate `c48863b` on [Windows and Ubuntu CI](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46884139528): 108 tests discovered per OS, all six staging tests passed, Windows one unrelated skip, Ubuntu ContextCanon drift check passed. Owner preview prepared in `docs/legacy-instance-staging.md`. Recheck the exact final head at the merge gate.
- [x] Owner completed practical preview, explicit apply, Git/SQLite verification and squash merge of PR #32 (`19296a0`). Exact review head `c95a98c` passed [Windows and Ubuntu CI](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46884394744).
- [x] Record accepted baseline and next S04 gate in this documentation checkpoint (review separately; no new implementation).

### S04 #12 — implementation checkpoint (conventional mode)

Purpose: add engine-neutral, explicitly sourced provenance to SQLite without changing existing inference policy or process ownership.

- [x] Read accepted baseline, #12, workflow and runtime ownership contract; identify v9 schema and existing v8 migration path.
- [x] Implement atomic additive schema migration, future-version guard, no mutation of existing v8/v9 rows, and unified views.
- [x] Connect managed and attached request/lifecycle evidence to the new schema without inventing runs or observed parameters; separate loaded configuration and explicit native probe facts.
- [x] Verify synthetic fresh/v8/v9 databases, idempotence, rollback, request privacy and lifecycle behavior: initial review head `b1a0057` passed [Windows/Ubuntu CI](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46909520256). Additional HTTP-to-SQLite and configuration snapshot coverage passed on the implementation head below.
- [x] Prepare offline copy-only owner review in [docs/S04-provenance.md](docs/S04-provenance.md).
- [x] Verify final implementation head `b8ba94c` on [Windows/Ubuntu CI](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46910398407): 113 tests discovered per OS, Windows 112 passed / one pre-existing platform skip, Ubuntu 113 passed; S04 real SQLite behind mock HTTP, migration/rollback/interruption tests and ContextCanon check passed. This documentation-only checkpoint follows; exact PR-head CI must remain green before owner acceptance.
- [x] Exact review head `28df233` passed [Windows/Ubuntu CI](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46910643893).
- [x] Owner completed copy-only migration on Speedy, opened the migrated copy in DataGrip, confirmed historical tables and query results, new empty tables, and accepted the result without manual row-by-row comparison (script provides automated comparison). Owner squash-merged PR #38 as `ee81597`; #12 closed.
- [x] Record accepted baseline and next S05 gate in this documentation checkpoint. Native metric collection and live S04 runtime acceptance remain outside the offline migration test.

No production database or engine action; no S05–S10 implementation. GitHub API branch edits are used because local Git network access is unavailable.

### Historical next gate after S04

**Next gate:** [S05 #13](https://github.com/SomeSunlight/Llama_Dispatcher/issues/13), native Strata operational telemetry, on accepted main after baseline documentation closure. S04 is accepted; establish the native endpoint contract, bounded read-only collection, deduplication and honest correlation before owner testing in isolation. Keep the separate staged `Speedy_Win` snapshot for owner testing; do not migrate the actual historical or active S03 database or start a second engine. S05–S10 and deferred external updater/Swift retain their original order. Refer to [STATE.md](STATE.md).

---

## S03 role-routing integration checkpoint — live use, 2026-11-07

**Historical November 7 review candidate (subsequently accepted):** PR #30 and matching AIW PR #45 were subsequently squash-merged into `main`. Their exact-head review CI and live test evidence below remain a historical record; the active continuation is above.

**Operator-verified real usage:**
- Native Strata remains one externally owned backend. Attached Dispatcher advertises `sparringpartner` and `agent` as independent public model aliases targeting the same physical model. The authenticated Caddy HTTPS path and independent S02 identities work from native Windows Open WebUI and remote WSL Open WebUI/Goose.
- `default` S02 policy injects the configured role parameters. Real `metrics_proxy_requests` evidence includes `client_model=agent`, `policy_mode=default`, `reasoning_effort=none`, sampling defaults, and `source=dispatcher_policy`; the operator observed non-reasoning agent behavior. Real Goose calls have `client_model=sparringpartner`, `reasoning_effort=high`, HTTP 200 and `finish_reason=tool_calls`. Requests preserve the same `target_model`; no second inference process or metrics migration was required.
- **Goose planner/subagent orchestration is separate:** `GOOSE_SUBAGENT_*` selection does not make every root request a subagent call. Evidence so far proves the root Goose/provider request path, **not** a successfully invoked separate `agent` subagent. Treat this as an external Goose setup/test gate, not an incomplete alias-routing contract.

**Remaining work stays independent:** S04/S05/S06 telemetry/history, S07 deterministic engine launch plans and the old 3090 ensemble remain separately gated. [PR #32](https://github.com/SomeSunlight/Llama_Dispatcher/pull/32) is stacked on #30 and must be rebased/re-reviewed when #30 is squash-merged; do not merge legacy history staging as part of the two-role milestone. AIW's native Strata/Kaspersky-integrity hardening [issue #53](https://github.com/SomeSunlight/ai-workstation/issues/53) is the next urgent native-host focus after the baseline merges. Preserve direct-Strata rollback, client credentials, old instance data and running service ownership.

---

## Review gate — resilient owned-directory cleanup (#28 / PR #29)

**Historical review (subsequently merged):** PR #29 was squash-merged into `main` on 2026-11-03; the checklist below is the pre-merge record.

Purpose: apply the shared [Development Workflow filesystem-cleanup contract](https://github.com/SomeSunlight/context-canon/blob/main/nodes/library/development-workflow/docs/filesystem-cleanup.md) to isolated S02/S03 test fixtures. Do not change inference-engine/process ownership, Strata, Caddy, SQLite or production gateway operation.

- [x] Replace S02 disposable private-client TemporaryDirectory cleanup with bounded retry, safe link refusal and non-masking warnings for persistent locks.
- [x] Replace S03 silent Windows recursive deletion with scoped, repeatable cleanup and later pruning of stale, recursively fileless owned session skeletons only.
- [x] Add offline Python and Windows PowerShell regressions; owner ran and passed the isolated tests locally on Windows.
- [x] Accept GitHub Parent `0.1.9-draft` with inherited Development Workflow `0.3.8-draft`, regenerate/verify the root and local Child ContextCanon packages; no hand-written pins.
- [x] Confirm exact-head Ubuntu/native Windows CI for code plus ContextCanon acceptance ([run #41675465667](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/41675465667)).
- [x] Owner squash-merged [PR #29](https://github.com/SomeSunlight/Llama_Dispatcher/pull/29) on 2026-11-03; this historical review gate is complete.

---

# PLAN — Multi-engine Dispatcher: attach-first, external process supervision

**Planning revision:** 2026-10-25 (S02 and PR #25 accepted baselines recorded; runtime design unchanged).
**Epic:** [#8](https://github.com/SomeSunlight/Llama_Dispatcher/issues/8).
**Baseline:** S00 [#19](https://github.com/SomeSunlight/Llama_Dispatcher/issues/19) was owner-tested across three Windows/WSL installations and [PR #20](https://github.com/SomeSunlight/Llama_Dispatcher/pull/20) merged into `main` on 2026-10-19.
**Accepted S01:** [PR #22](https://github.com/SomeSunlight/Llama_Dispatcher/pull/22) owner-tested (unit, live, SQLite and tiny streaming/nonstreaming inference) and squash-merged 2026-10-20. **Accepted S02:** [PR #23](https://github.com/SomeSunlight/Llama_Dispatcher/pull/23) squash-merged 2026-10-24. **Next implementation gate:** S03 [#11](https://github.com/SomeSunlight/Llama_Dispatcher/issues/11), pending its own scoped approval.

> This document defines the **intended future boundary**, not a claim that the current Dispatcher is already attach-only. The currently accepted llama.cpp managed-start path remains functional until a separately approved transition explicitly retires it.

## 1. Goal and observed operating reality

- **Speedy_Win + Strata / Qwen3.8 Flash Next IQ3_S** is the primary local inference platform. The existing Strata `127.0.0.1:8080`, Caddy HTTPS `/strata/v1`, Goose and Open WebUI usage are the working reference, not a platform to rebuild.
- The laptop's local large-model inference is experimentally useful but not production-viable at acceptable reliability/resources; it is **not** a performance or migration acceptance blocker. The laptop primarily consumes Speedy's service over the home network; remote clients must retain authentication and secure transport.
- Useful Logseq MCP integration with Strata/Open WebUI is already observed. Semantic indexing and other MCP/CLI services are planned in a **separate services-management workstream**, not in the Dispatcher backend abstraction.
- The immediate value is **Dispatcher features for the existing Strata process**: aliases and per-client policy, robust tools/vision/streaming/reasoning semantics, request provenance, and subsequently metrics. Do not require a new supervisor before enabling this.

## 2. Architecture decision — who owns what

| Domain | Owner | Boundary |
| --- | --- | --- |
| Ensemble/profile/model defaults, precedence, engine-specific semantic compilation, alias mapping | **Dispatcher** | Single source of model policy and generation settings |
| OpenAI-compatible proxy, client identity, request policy, routing, inference/proxy metrics | **Dispatcher** | Attach to external engine endpoints; preserve declared / forwarded / observed provenance |
| Deterministic **launch-plan compilation** from a selected ensemble and machine-local runtime roots | **Dispatcher** | Outputs structured, versioned, secret-free plan; **does not execute it** |
| OS process start/stop/restart, child trees, resource admission, RAM/commit/VRAM safety, service dependencies, OS health, lifecycle events | **External service manager** | **Only authoritative supervisor** of managed processes, including Dispatcher, Strata, llama.cpp, Caddy and MCP services |
| Native model packaging, setup, calibration, low-level options and execution | **Strata or llama.cpp** | Do not reimplement engine-native procedures |
| Application-level tool providers (Logseq, transport, web and future MCP/CLI) | **Their own services** | Manager supervises when needed; Dispatcher is not an MCP registry |

**One supervisor** means no second restart loop, kill authority, process discovery-based takeover, or resource scheduling inside Dispatcher. Lightweight backend HTTP health/capability checks remain essential for proxy routing and are **not** OS process supervision. The Dispatcher must never kill an attached service.

**Transition:** Existing managed llama.cpp modes, benchmarks and evals remain backward compatible until replacement is explicitly accepted per instance. They are *legacy behavior*, not the desired long-term architecture. First Strata integration runs attach-only; no process migration is needed.

**Supervisor technology is not yet selected.** Evaluate native-host [Process Compose](https://github.com/F1bonacc1/process-compose) against the current Windows startup baseline, with Python for machine-specific planning, command UX and resource policy. Windows Task Scheduler and Linux systemd can bootstrap the supervisor. Do not promise Windows/WSL parity until tested; avoid making Docker a prerequisite for native Strata.

See [docs/runtime-ownership-contract.md](docs/runtime-ownership-contract.md) for the target handoff/LaunchPlan contract and transition safety conditions.

## 3. Invariants / acceptance policy

- **Owner-gated development**: one scoped issue → tests and PR → owner's local smoke testing and explicit approval → merge → next dependent gate. Keep a working `main`, rollback path, and independent instance migrations.
- **Readable commit history**: PR titles describe a user-visible outcome in clear, short language. Keep technical implementation details in PR bodies and commit details. Repository setting **Settings → General → Pull Requests → Allow squash merging → Default commit message → Pull request title** makes the squash title equal the reviewed PR title.
- **Do not break Speedy**: leave direct Caddy `/strata/v1` diagnostic route operational until Dispatcher `/v1` is authenticated and validated from Goose and Open WebUI; preserve current 131072 context, image/vision, runtime options and calibration.
- **Client identity before cutover**: distinct revocable credentials for Goose and Open WebUI; verify Caddy trust boundary, no attribution based solely on User-Agent or untrusted headers. No secrets/prompts/responses in Git, JSON plans, metrics or ordinary logs.
- **Observed vs declared**: maintain four facts separately: client request, Dispatcher policy, exact forwarded request, engine-observed behavior. Unknown remains unknown. Attached runs must never be recorded as Dispatcher-launched.
- **Portable configuration**: canonical precedence is model defaults → instance engine defaults → profile → ensemble entry → explicit runtime overrides. Avoid absolute OS roots in shared profiles; preserve independent `Speedy_Win`, `Speedy_WSL`, `Laptop_Win`, `Laptop_WSL` identities/data.
- **Safety**: no unexpected model download, relocation, calibration, Caddy cutover or automated restarts. External resource manager enforces co-residence and host memory headroom; Dispatcher provides only declared requirements and engine observations.
- **Resource realism**: severe RAM/VRAM/Windows commit pressure must fail explicitly or defer work rather than silently swap/overcommit and destabilize Strata. Do not treat CPU-only embedding as zero RAM consumption.
- **No speculative adapters**: begin with existing llama.cpp and Strata. No generalized plugin marketplace or new engine until a concrete need.

## 4. Ordered Dispatcher gates (individually owner-reviewed)

Checked boxes denote **merged and owner-accepted**, not merely coded. Preserve existing issue IDs so historical discussion stays navigable.

- [x] **S00 — [#19](https://github.com/SomeSunlight/Llama_Dispatcher/issues/19)**: Baseline characterization only. [PR #20](https://github.com/SomeSunlight/Llama_Dispatcher/pull/20) accepted and squash-merged on 2026-10-19; owner reports successful runs across three Windows/WSL installations. No production refactor.
- [x] **S01 — [#9](https://github.com/SomeSunlight/Llama_Dispatcher/issues/9)**: Extract small, capability-aware llama.cpp backend / compile vs proxy / attachment seams **without changing current managed llama.cpp behavior**. Tests from S00 are mandatory. Define endpoint-attachment contract. Requires S00 and this plan's approval. Owner accepted and squash-merged [PR #22](https://github.com/SomeSunlight/Llama_Dispatcher/pull/22) on 2026-10-20, including live inference regression.
- [x] **S02 — [#10](https://github.com/SomeSunlight/Llama_Dispatcher/issues/10)**: Per-client authentication/identity and explicit `default/enforce/passthrough` policy, preserving current clients until a tested migration. Requires S01; **required before any Strata production cutover**. Owner accepted and squash-merged [PR #23](https://github.com/SomeSunlight/Llama_Dispatcher/pull/23) on 2026-10-24; this does not authorize the later S03 cutover.
- [ ] **S03 — [#11](https://github.com/SomeSunlight/Llama_Dispatcher/issues/11)**: **First deliverable with real user value:** Strata HTTP attach-only adapter and proxy aliases; test long streaming/tool calling, vision, reasoning semantics, cancellation, large context and authentication against the currently running Speedy Strata. Do not start/stop Strata; preserve direct Caddy route as fallback. Requires S01 + S02; **external supervisor is NOT a prerequisite**.
- [x] **S04 — [#12](https://github.com/SomeSunlight/Llama_Dispatcher/issues/12)**: Additive engine-neutral SQLite/run/config/provenance schema. Attached process is observed, not owned; external supervisor is process-lifecycle authority. Can be designed with S02/S03 but implementation is a separately accepted PR.
- [x] **S05 — [#13](https://github.com/SomeSunlight/Llama_Dispatcher/issues/13)**: engine-neutral telemetry foundation with first Strata adapter, honest missingness, configuration/load context and independent proxy observations; see refinement block. Requires S03 + S04.
- [x] **S06 — [#14](https://github.com/SomeSunlight/Llama_Dispatcher/issues/14)**: Verified SQLite online backup/restore with local retention and opt-in sanitized Git snapshots. Requires stable S04; may be independently prioritized for data-protection reasons.
- [x] **S07 — [#15](https://github.com/SomeSunlight/Llama_Dispatcher/issues/15)**: Portable native Strata config handoff, **deterministic machine-readable LaunchPlan v1 compiler** and drift-safe previews/snapshots; preserve Strata-native setup/calibration. No engine process start by Dispatcher. Requires S03 and relevant S04 provenance design.
- [x] **S08 — [#16](https://github.com/SomeSunlight/Llama_Dispatcher/issues/16)**: **Redefined:** external supervisor handshake, ownership/attach/detach state reporting, readiness and launch-plan/run correlation, compatibility migration from legacy managed startup. **Do not implement** a second start/stop/restart supervisor inside Dispatcher. Requires S07, S04 and a separately proven external-manager contract.
- [ ] **S09 — [#17](https://github.com/SomeSunlight/Llama_Dispatcher/issues/17)**: Import native Strata calibration/history and offer explicit handoff for opt-in native calibration with operator/manager approval; no Dispatcher process scheduling. Requires S07, S04 and manager handoff for active calibration.
- [ ] **S10 — [#18](https://github.com/SomeSunlight/Llama_Dispatcher/issues/18)**: Heterogeneous aliases/HTTP routing to multiple *attached* engines and consistent telemetry. No engine process ownership; process admission, OS memory and restart remain external. Requires accepted multi-engine routing/config contracts and tested supervisor safety where co-resident processes are used.

S03 is the earliest meaningful Speedy/Strata integration gate. S04–S10 are **not** authorization to implement everything after S01. Dependency changes require an explicit PLAN review.

## 5. Parallel external-service-manager workstream (different repository)

This is the **target design**, not a claim that a repo or process manager already exists:

- **M00 / discovery:** inventory the accepted Speedy Windows PowerShell start of Strata, Caddy and Open WebUI; reproduce non-destructive health/ownership checks and reliable graceful shutdown. Compare Process Compose with native OS supervisor facilities. Select tooling only after Windows proof.
- **M01 / viable service manager:** Python configuration/CLI + chosen supervisor, idempotent start, health, logs, stop, identity ownership, rollback, no double-start. Test Windows first, then WSL, then native Linux when available. Do not require Dispatcher changes for initial service management.
- **M02 / background services:** manage existing Logseq MCP, incremental LanceDB indexer and CPU-only llama.cpp embedding service with bounded RAM/CPU use; verify sleep/load behavior and embedding API timeout before promising on-demand availability. Keep private Logseq graph and vectors outside Git.
- **M03 / Dispatcher handoff:** consume LaunchPlan v1 from S07, launch engines according to policy, publish **observed** receipt (PID/start time/config hash/endpoints) and run health; Dispatcher attaches independently. No parallel process owner.
- **M04 / extensibility:** add explicitly approved MCP/CLI services (e.g. web and SBB lookup) via appropriate stdio/HTTP mechanisms, not a permanent daemon per tool. Tool permissions restricted; no unconstrained LLM process-management access.

The external workstream can advance **in parallel** with S01–S03. It is not a new blocker for getting Strata behind Dispatcher.

## 6. Instance migrations and operational rollout

Independent instance repositories remain separately owned; each migration gets a dry-run diff, rollback and an owner approval:

- [ ] [Speedy_Win #3](https://github.com/SomeSunlight/Llama_Dispatcher_Speedy_Win/issues/3) — **first production Strata attach/cutover** after S03; keep direct Caddy Strata route until verified.
- [ ] [Speedy_WSL #2](https://github.com/SomeSunlight/Llama_Dispatcher_Speedy_WSL/issues/2) — defer until a real local use case; preserve WSL identity/data.
- [ ] [Laptop_Win #3](https://github.com/SomeSunlight/Llama_Dispatcher_Laptop_Win/issues/3) — optional/experimental local inference, not a production-performance target.
- [ ] [Laptop_WSL #3](https://github.com/SomeSunlight/Llama_Dispatcher_Laptop_WSL/issues/3) — WSL local inference is optional; remote access to Speedy does **not** require a laptop backend migration.

Do not copy metrics DBs or host-specific roots across machines. Client-side use of Speedy from laptop should be secure and should not start another Strata process.

## 7. Existing issues whose scope must be reconciled

- [#16](https://github.com/SomeSunlight/Llama_Dispatcher/issues/16) currently describes an in-Dispatcher lifecycle supervisor. **Supersede that implementation scope**, preserve its history, and redirect process management to the new services workstream.
- [#18](https://github.com/SomeSunlight/Llama_Dispatcher/issues/18) has process admission/start/stop in Dispatcher. Move those to the manager; retain heterogeneous model routing and metric semantics.
- [#15](https://github.com/SomeSunlight/Llama_Dispatcher/issues/15) owns native Strata config handling and a versioned, side-effect-free launch-plan compiler.
- [#17](https://github.com/SomeSunlight/Llama_Dispatcher/issues/17) must hand native calibration execution to the engine/manager, not become an engine launcher.
- [#4](https://github.com/SomeSunlight/Llama_Dispatcher/issues/4) concerns host-memory monitoring during startup, now primarily external-manager scope. Preserve Dispatcher engine-observed diagnostics.
- [#7](https://github.com/SomeSunlight/Llama_Dispatcher/issues/7) configuration ownership remains relevant; adjust documentation to make launch-plan ownership explicit.

The issue bodies from the 2026-10-16 roadmap may still describe the **old** process-manager design until the owner approves this planning PR. Do not implement their conflicting portions.

## 8. How to resume safely

1. The accepted S00, S01 and S02 baselines are recorded above; do not reopen them without a separately scoped issue.
2. With the ContextCanon-only [PR #25](https://github.com/SomeSunlight/Llama_Dispatcher/pull/25) merged and its baseline recorded, take up **S03 #11** in a separate owner-reviewed implementation PR. Keep the existing Speedy Strata process and direct Caddy route as reference/fallback.
3. Advance telemetry, compilation and external supervisor integration in their separately approved gates, then selectively migrate instances. No forced move to an external supervisor for S03.

**Next implementation gate:** S03 #11, Strata attach and authenticated proxy aliases.

## 9. ContextCanon parent migration — [#24](https://github.com/SomeSunlight/Llama_Dispatcher/issues/24)

This isolated context-maintenance block is tracked by [PR #25](https://github.com/SomeSunlight/Llama_Dispatcher/pull/25). It changes ContextCanon authoring, accepted packages and their deterministic outputs, plus the relevant CI verification step; it does not change Dispatcher runtime behavior.

- [x] Remove the outdated ContextCanon Foundation import and use the GitHub Parent, inheriting Development Workflow.
- [x] Adopt the exact GitHub package using ContextCanon, propagate to local Children, and regenerate/verify the context packages. Owner performed the ContextCanon-managed migration.
- [x] Replace machine-specific Source discovery configuration with the portable Git repository and eliminate stale Foundation discovery mappings.
- [x] Update CI to pin the compiler supporting the accepted packages and verify all local Context Nodes.
- [x] Confirm the review candidate passes required Windows/Linux CI, including generated ContextCanon output and zero drift; reverify the exact final head after the final checkpoint commit.
- [x] Owner approved and squash-merged PR #25 on 2026-10-25 (accepted `main` commit `c6a1a9bf4f3b1a7c5e20fdf965fc4c4a4fe5e43e`).
- [x] Reconcile the post-merge accepted baseline in `PLAN.md`; S03 #11 is the next independently reviewed implementation block.

Future ContextCanon authoring/discovery improvements and the generated project map are tracked separately in [context-canon #123](https://github.com/SomeSunlight/context-canon/issues/123) and [#124](https://github.com/SomeSunlight/context-canon/issues/124), and are not prerequisites for this PR.

## 10. S03 implementation checkpoint — [#11](https://github.com/SomeSunlight/Llama_Dispatcher/issues/11)

**Status (2026-11-01):** draft review [PR #27](https://github.com/SomeSunlight/Llama_Dispatcher/pull/27), mock/CI verified; **real Speedy Strata connection is still awaiting owner testing**. The travel-laptop attempted Qwen3.6 UD-Q4_K_XL native Strata boot but failed on RTX 500 Ada 4-GiB VRAM before engine readiness (missing 1159 MiB for hybrid expert buffers); this is hardware capacity, not an S03 HTTP result. Speedy/Windows already operates native Strata successfully. Scope is opt-in, attached HTTP, no instance migration or Caddy cutover.

- [x] Verify accepted S02/PR #25/#26 baseline and establish a separate S03 review branch.
- [x] Define strict attach configuration, credential isolation, request reasoning resolution and unavailable behavior in deterministic contract tests.
- [x] Implement Strata HTTP attachment and probe/alias/proxy with no engine subprocess or lifecycle control; keep llama.cpp serve, bench, eval and legacy proxy unchanged.
- [x] Verify HTTP status, SSE/cancellation, tool/vision content forwarding, authentication separation, redacted debug previews and existing S00–S02 regressions in 87 mock/unit tests on Windows and Ubuntu CI. This is not native Strata validation.
- [x] Document laptop-first smoke/rollback, automated observations and deferred Speedy owner gates; open draft review PR #27.
- [x] Record the failed native **laptop** model initialization as an unrelated host-memory limit; do not require further laptop model downloads to advance S03.
- [x] Prepare a **real Speedy/Windows owner smoke**: one-command disposable PowerShell launch, native model-ID discovery, independent S02 test identity, strict loopback-only Dispatcher bind, explicit no-inference discovery first, opt-in tiny real nonstream+SSE, read-only SQLite audit inspection, sanitized report and cleanup. Add isolated tests and Windows PowerShell syntax CI; keep native Strata and Caddy intact.
- [ ] Owner runs `scripts/s03_speedy_smoke.ps1` on Speedy with its already-running Strata; then opts into `-Inference`. Record actual API compatibility, model ID, policy outcome, streaming, SQLite evidence, exceptions and engine version, without sharing keys or prompt content.
- [x] After the first Speedy native smoke, add an owner-controlled existing-gateway trial: a foreground-only S03 Dispatcher on the existing port 8001 in a separate instance, one transitional hashed S02 `home-gateway` identity derived from Speedy's DPAPI secret, explicit Caddy Authorization forwarding (dry-run by default, opt-in apply/rollback), and a Goose/WSL checklist without adding an HTTPS route. Keep Strata/Caddy native process ownership unchanged.
- [x] Extend Windows CI to syntax-check both scripts and exercise a synthetic CRLF Caddyfile dry run without altering it; verify Linux regressions on code head `85498aee37deb1001683ad3e63f5647ae2f4048a` ([run #41362797438](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/41362797438)). **No real Caddy reload has been performed by this PR.**
- [ ] Owner runs the long-lived S03 foreground trial on Speedy (checking that 8001 is free), applies the gateway change only after the local S02 auth checks, and verifies Goose from Laptop/WSL uses the existing Caddy `/v1` route.
- [ ] Owner separately verifies representative complex Goose/Open WebUI traffic, reasoning/tools/vision/cancellation on Speedy; keep the direct Caddy `/strata/v1` path available. This is the meaningful functional acceptance; no automatic production cutover.
- [ ] Owner reviews actual evidence and explicitly approves; perform exact-head checks before a separately authorized merge. Speedy/Caddy/Goose/Open WebUI production cutover is a different owner gate.


## S05 implementation block — #13 (conventional mode)

- [x] Confirm accepted S04 and documentation baseline (9b3ede3).
- [x] Verify upstream native API field semantics and identity boundaries (Niko1221/Strata 03bb4f4; Speedy version still unknown).
- [x] Implement bounded opt-in collection and persistent native evidence using S04; no engine ownership or speculative request join (schema v11, default off).
- [x] Author focused tests, SQL review queries and isolated Speedy instructions; execution/CI not yet confirmed.
- [x] Verify code review head and record limitations. Initial [run 46921005602](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46921005602): Ubuntu passed incl. ContextCanon; Windows 120 passed, one skip and one error in review-path normalization. Fixed trusted-root canonicalization without permitting symlinks/junctions and extended read-only smoke to v11. Exact code head `a45c11fcee7553ccc78b5030b747557b9f80490b`, [run 46921399786](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46921399786): 123 tests on each platform, Windows one platform skip; both jobs and ContextCanon zero-drift verification green. Final docs-only checkpoint CI is tracked in draft PR #40; owner gate remains open.
- [x] Initial review gates superseded by the refined v12 review block below; technical review completed, merge remains a separate gate.

## S05 refinement — #13, PR #40 (owner direction 2026-12-03)

**Purpose:** a stable, small telemetry foundation for heterogeneous engines and real Hermes workflows. Performance without load context is incomplete. Prefer reliable independent measurements, preserve engine-specific evidence, and stop when the foundation works; no optimization campaign. See [owner direction checkpoint](https://github.com/SomeSunlight/Llama_Dispatcher/issues/13#issuecomment-7389812312).

- [x] Record owner live findings: v0.1.44.1 lacked history IDs; updated engine 0.1.72 returns native IDs, 12 request rows and no duplicate identities reported; actual /metrics field inventory received. Initial code CI remains historical evidence.
- [x] Sharpen [S05 specification](docs/S05-strata-telemetry.md) and STATE; distinguish implemented v11 behavior from planned changes; document scope and acceptance. Documentation checkpoint only; no runtime or schema changes.
- [x] Inspect bounded authenticated /v1/telemetry response on Speedy against existing /metrics evidence and upstream status contract (no extra status request needed for selection). Keep /metrics for full history/config/cache; telemetry v1 for instance/load/activity; status only as unsupported-endpoint fallback. Record bounded activity ring, native ID/sequence dedup, missingness and hardware discrepancy in spec. Active-slot coverage remains for smoke. No API monitor.
- [x] Refine existing S04/S05 storage with a small engine-neutral contract, source/provenance, versioned observed configuration and validated bounded native JSON extensions; preserve existing tables, views and review data with additive migration if needed. Test missing values, identities, reset boundaries and one non-Strata synthetic example; no new real engine adapter.
- [x] Reuse Dispatcher measurements and add only missing reliable request interval/overlap facts; distinguish in-flight from engine-active; verify alias/Thinking/sampling forwarding on synthetic requests without content capture. Capture requested/effective slots and useful native load/cache/sensor observations where available, not a full scheduler trace. Schema v12 and synthetic contract tests implemented; code head 1277f15 passed both platforms.
- [x] Focused automated regression: v11 migration/marked resume, native event/ID dedup across sessions, gaps, counter resets, config revisions, missingness, bounded JSON and alternative-engine fixture; HTTP role/overlap tests. Code head `1277f156e195b7804feccd2ca90427fb66686e98`, [CI run 47221298180](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/47221298180): 130 tests each, one Windows platform skip, Windows PowerShell checks and Ubuntu ContextCanon green. Earlier failures (stale schema assertion, local field shadowing and coarse Windows monotonic clock for short test calls) corrected. Final docs checkpoint CI separate.
- [x] Integrated Speedy loopback HTTP smoke: owner log 2026-12-04 local time, all four real inference calls (stream/nonstream for each alias) HTTP 200, both SQLite audits verified, auth/preview/control checks pass, same native model, test listener stopped. Final code+docs head `be7e0b6` [CI 47221853689](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/47221853689) green before this evidence checkpoint.
- [x] Integrated v12 SQL evidence (owner log 2026-12-04): both endpoints ok twice, history 12 -> 16 with exactly four new requests; overlapping native rings seq 17..48 and 33..64, gap 0; configuration IDs unchanged (2 and 3); twelve lifecycle results and four completed independent proxy intervals, no recorded overlaps. A small TTFT/interval discrepancy (8 ms) exposed mixed clocks; unify both proxy paths on perf_counter for start, first bytes and finish, with regression assertions. No historical rewrite.
- [x] Close technical review on owner direction 2026-12-04: the existing integrated HTTP and SQL evidence, automated migration/restart-dedup tests and final clock correction are sufficient. Exact code head `5088eea762c40eb140c7494c5bc7a52261e4cd5d` [CI 47227751120](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/47227751120) passed Windows/Ubuntu. Standalone resume success is owner-reported; the final standalone PRAGMA/dedup output and results of the longer Hermes session were not supplied. Do not claim these checks passed. No more isolated trials required by owner; retain the evidence and uncertainty.
- [x] Defer the real role-alternation/cache study and optional parallel=2 capacity/overlap trial to later operational work if useful. Keep parallel=1 and current model/settings; no restart or optimization required. No NemoClaw issue, change or upgrade in this block.
- [x] Owner accepted PR #40 and squash-merged it as `384e3fa`. Final review head `f3d4097` passed [CI](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/47331185831). Issue #13 closed. Parallel 1 remains the reference. Continue with S06 before productive migration.

**Deferred (not S05 acceptance gates):** 3/4 slots, long-context stress or systematic benchmarks, batch-MTP/tuning, comprehensive native field/history capture, independent OS/NVML collector, high-frequency tracing, per-request engine-effective parameter introspection if unavailable, real second adapter, visualization and general monitoring framework. Real Hermes projects (including CLI/MCP/web/tool work) will drive later optimization only if a concrete need emerges.
