# STATE — Llama Dispatcher (2026-12-02)

> **Current accepted baseline and next gate.** This file is a concise operational snapshot, not a replacement for [PLAN.md](PLAN.md), [CONTEXT.md](CONTEXT.md) or the separately versioned instance configuration. Only accepted facts go here; future intentions are identified explicitly.

## Accepted repository / user-reported operation

- Dispatcher `main` includes the S03 multi-client native Strata attach and two-role integration, squash-merged in [PR #30](https://github.com/SomeSunlight/Llama_Dispatcher/pull/30) on 2026-11-07. AI Workstation PR #45 and later Windows Strata launcher/security PR #54 have also been merged to AIW `main` (AIW #53 remains a separate issue).
- Owner previously reported `C:\Services\AI\Llama_Dispatcher` and `C:\Services\AI\ai-workstation` were clean and on `main` and the existing native Strata/Dispatcher/Goose setup is used productively; the current local checkout revision after PR #32 has not been reverified. This report does **not** independently establish the exact running binary/Strata version or active private file paths.
- One native Strata engine is owned by AIW/Process Compose; attached Dispatcher authenticates three independent S02 application clients (Goose WSL, WSL Open WebUI, Windows WebUI) and exposes `sparringpartner` / `agent` as aliases to the **same** model. Existing S03 request SQLite provides client and forwarded-parameter evidence. Goose's S02 `default` policy merges role defaults with request parameters, with explicit request values taking precedence.
- Active S03 configuration is temporary: private `-RoleAliasesFile` role JSON is read at Dispatcher start; a derived `strata-attach.json` is regenerated. The original `Speedy_Win` versioned model/engine/profile/ensemble policy and historic SQLite have **not** been cut over. S03's `Speedy_S03_Stage` database remains separate.
- The owner has not supplied confirmation of a live S07 LaunchPlan cut-over, unified engine-observed telemetry, automatic historical SQLite reconciliation or successful Goose subagent `agent` invocation. Treat them as open or unknown, not achieved.
- `sparringpartner` currently has documented `reasoning_effort=high` role intent, `agent=none` plus focused sampling. Switching the sparring partner to `medium` is **deferred by owner choice to the controlled ensemble cut-over**, and Strata's real interpretation must be tested.

- [PR #32](https://github.com/SomeSunlight/Llama_Dispatcher/pull/32) was owner squash-merged into main as `19296a09ff6904c47f4066e87eb516cee23d9abe` on 2026-12-02; #35 closed. [Exact review head CI](https://github.com/SomeSunlight/Llama_Dispatcher/actions/runs/46884394744) passed Windows and Ubuntu. The original diverged branch remains at `recovery/pr-32-pre-rebuild-7c66f71`. Owner reports successful preview and apply in a separate test checkout, matching Git HEAD, clean status and SQLite integrity `ok`, `user_version=8`. This is a staged historical copy, not a productive cut-over; preserve the separate source and S03 histories.

## Open plan, without new architecture

1. Complete the original gates, owner-reviewed in order: [S04 #12](https://github.com/SomeSunlight/Llama_Dispatcher/issues/12) engine-neutral SQLite provenance → [S05 #13](https://github.com/SomeSunlight/Llama_Dispatcher/issues/13) Strata operational metrics → [S06 #14](https://github.com/SomeSunlight/Llama_Dispatcher/issues/14) consistent backup/snapshots and safe history reconciliation → [S07 #15](https://github.com/SomeSunlight/Llama_Dispatcher/issues/15) one-source-of-truth instance/ensemble compile-only LaunchPlan → [S08 #16](https://github.com/SomeSunlight/Llama_Dispatcher/issues/16) owner-controlled AIW-supervised cut-over with `medium` thinking → [S09 #17](https://github.com/SomeSunlight/Llama_Dispatcher/issues/17) native Strata config/calibration handoff → [S10 #18](https://github.com/SomeSunlight/Llama_Dispatcher/issues/18) heterogeneous aliases/engines.
2. **After the original roadmap stabilizes:** standalone approval-gated Strata updater [AIW #87](https://github.com/SomeSunlight/ai-workstation/issues/87); then [AIW #88](https://github.com/SomeSunlight/ai-workstation/issues/88) isolated Swift 1.5 evaluation. Published Strata supports Swift 1.5 as a separate **GGUF family**; the ~310 MB `nchapman` PEFT BF16 LoRA is *not verified* as loadable into the current quantized Qwen IQ3_S pack. Do not assume improved decoding tokens/s; the documented Swift advantage is fewer reasoning tokens / lower answer latency, subject to local A/B evaluation.

## Controls / next action

- No service stop, restart, install/download, new model, key rotation, new model process, overwrite of either SQLite database, legacy code replacement, automatic merge or private Windows configuration edit was done for this documentation checkpoint.
- **Next chat:** read root `CONTEXT.md`, this `STATE.md`, top of `PLAN.md` and [S04 #12](https://github.com/SomeSunlight/Llama_Dispatcher/issues/12). Work on an isolated review branch using synthetic DB fixtures; retain the staged historical copy for owner-controlled checks. No productive migration, S07 cut-over or external updater experiments.

## S04 review branch — not accepted

[PR #38](https://github.com/SomeSunlight/Llama_Dispatcher/pull/38) on the isolated `s04-engine-neutral-provenance` branch implements the v10 schema, managed/attached evidence, migration checks and offline copy-only owner procedure in [docs/S04-provenance.md](docs/S04-provenance.md). See active PLAN for verification state. No production database was opened or migrated; the accepted baseline above remains unchanged.

Initial review head `b1a0057` passed Windows and Ubuntu CI; check the exact current PR head before owner acceptance. The practical Speedy test remains open.
