# S08 · One controlled Speedy handoff

**The owner accepted this handoff on 2026-12-07.** The [acceptance record](../STATE.md#accepted-s08-production-baseline) documents the production result. The following procedure describes the original transition and rollback. The accepted S07 test stands. The change in the native declaration is Parallel 2 → Parallel 1. The change in request policy is `sparringpartner` high → medium. The agent retains none and its focused sampling. Both aliases select the existing Qwen model.

| Component | Revision and responsibility |
| --- | --- |
| [Speedy instance PR #4](https://github.com/SomeSunlight/Llama_Dispatcher_Speedy_Win/pull/4) | Three additive YAML inputs to review first. The stable machine GUID, historical `3090.yaml` and its four aliases retain their existing meaning. |
| Dispatcher S08 | Compiles that checkout, stages the snapshot into the private AIW service declaration and consumes the host receipt. |
| [Windows AIW](https://github.com/SomeSunlight/ai-workstation/tree/f5cf787482002dfa0e8361b94f3374021d686464) | Existing native child, DPAPI environment, approved launch hashes, Process Compose dependency/readiness, verified supervisor and TCP/process-tree inventory. No AIW patch. The preflight prints the installed checkout revision. |

## Read-only preflight

In PowerShell 7.4+, prepare only the **test** checkouts below. Start with clean code and instance worktrees. The fetches also work with the single-branch test clone. Keep both review commits and the printed plan SHA-256 for the maintenance window.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-Location 'C:\Services\AI\Llama_Dispatcher-Test'
git fetch origin refs/pull/44/head
git switch --detach FETCH_HEAD
git -C instances/Speedy_Win fetch https://github.com/SomeSunlight/Llama_Dispatcher_Speedy_Win.git refs/pull/4/head
git -C instances/Speedy_Win switch --detach FETCH_HEAD
git rev-parse HEAD
git -C instances/Speedy_Win rev-parse HEAD
uv sync --frozen
.\scripts\s08_speedy.ps1
```

`[PASS]` means the reviewed instance compiles, the deployed declarations match within the two intended changes, the installed AIW verifier accepts the existing rollback approval, both Caddy routes are present, the S02 registry includes three distinct application identities with the Hermes gateway selection on default, and the S06 recovery archives pass their isolated restore/integrity checks. The checks print each backup date and verify the recorded absolute source. The preflight reads private inputs and extracts backups into disposable scratch. It sends no inference request. `[BLOCKED]` means stop at the named input. For existing backups outside the default store, append `--store <directory>` or repeat `--backup <archive.zip>`. If a backup is missing, create the corresponding private S06 archive in an approved backup step using `uv run --frozen python scripts/metrics_backup.py create --instance <absolute-instance-directory>`. Rerun the preflight. Keep raw native files and keys on Speedy.

The laptop runs Hermes Agent in a NemoClaw/OpenShell sandbox. S02 sees the credential presented to Speedy by the gateway. The registry contains operator-assigned IDs. A unique ID with a `hermes` name component is selected for review. For a different or ambiguous label, pass `--agent-client ID` using the ID of the credential already bound at the gateway. Both WebUI IDs can likewise be selected with `--wsl-webui-client ID` and `--windows-webui-client ID`. Reuse the selection when staging. The preflight prints IDs and policy modes. Confirm actual usage by sending a Hermes request during acceptance and checking its SQL client ID. Keep the provider credential at the OpenShell boundary.

A pending identity selection or non-default Hermes policy produces `[REVIEW] S02`. The read-only preflight continues through the independent recovery checks. If those pass, the final `[BLOCKED] Other read-only checks passed` identifies the outstanding cut-over condition. A passthrough identity forwards the client’s own parameters and skips the role defaults. Multiple WebUI registrations can have the same policy; verify the active ID in the Stage DB after a request from the relevant UI.

## Owner-authorized maintenance window

1. Record the current production **code HEAD**, current AIW status, and a successful authenticated model listing on the existing Caddy `/strata/v1/models`. Set the PowerShell error preferences above. Run `aiw down`, let AIW finish its shutdown checks, then inspect `aiw ports`. Required service ports must be free. AIW retains lifecycle and retry authority.
2. Select the reviewed Dispatcher revision under `C:\Services\AI\Llama_Dispatcher` (fetch/switch as above, or the accepted main containing it). Run `uv sync --frozen`. For a missing production `instances\Speedy_Win`, seed a **new** independent instance using the accepted staging command below. If it already exists, inspect its identity, Git state and history and use that checkout. Preserve a previously accepted combined history in place. This procedure starts from a copy of the historical Speedy stream for an empty destination. The complete S03 Stage remains separately queryable. A combined-history rebuild is a separate S06 operation.
3. Select the reviewed instance revision in the production instance using the same two instance Git commands as above. Take fresh S06 archives of the stopped Stage and the destination before its first S08 write. Preserve the historical source archive. The script locates Stage relative to the installed S03 launcher and checks that its file and the destination differ. New receipts and measurements go to `C:\Services\AI\Llama_Dispatcher\instances\Speedy_Win\data\metrics.db`.

```powershell
# Step 2, only for an absent destination, after approval
Set-Location 'C:\Services\AI\Llama_Dispatcher'
uv run --frozen python scripts/stage_legacy_instance.py --source-instance 'C:\llama-cpp\Llama_Dispatcher\instances\Speedy_Win' --destination-checkout $PWD --destination-name Speedy_Win --apply
# Step 3, after selecting the instance commit
uv run --frozen python scripts/metrics_backup.py create --instance Speedy_S03_Stage
uv run --frozen python scripts/metrics_backup.py create --instance Speedy_Win
```

4. If the **confirmed** Hermes registration requires a policy change, include it in the authorized stopped window. Record its original policy, confirm AIW owns the registry referenced by S03, then use `aiw client set-policy <registered-id> --policy default` and `aiw client render`. Check that the rendered file is the configured registry. This reuses the protected credential. On rollback, restore the original policy with the same two commands while stopped, before the S03 restart.

   In the production checkout, stage with **the digest saved from the test preflight**. AIW's start mutex protects the stopped-state check and host-file replacement. The new private directory defaults to `%LOCALAPPDATA%\Llama_Dispatcher\S08`. It holds the original host declaration and integrity approval, the new snapshot and later receipts. An existing directory is preserved. Use a fresh `--work <absolute-private-directory>` for an intentional new attempt. If staging fails before source replacement, AIW still has the original declaration. Retain any partial staging directory for inspection.

```powershell
.\scripts\s08_speedy.ps1 --stage-digest '<reviewed-plan-sha256>'
aiw host validate
aiw host integrity-review
```

5. Inspect the executable, arguments digest and file hashes. The expected added integrity inputs are the reviewed plan and native config unless already covered. After accepting that review, use AIW's existing commands below. AIW starts Strata once, using the plan argv array and its existing private environment. It starts the foreground Dispatcher after native readiness. The Caddy and WebUI service declarations carry over.

```powershell
aiw host integrity-approve
aiw host render
aiw check
aiw up
aiw status
```

## Receipt and failure semantics

The AIW Dispatcher child checks the snapshot against a fresh compilation and the reviewed digest. It uses the installed AIW ownership functions to verify the Process Compose identity, both descendants and the listener. It compares the live listener's executable/venv launch chain, creation time, cwd and ordered argv. It verifies the advertised model with authenticated `GET /v1/models`. The receipt identifies the HTTP listener process. The native inference worker can be another child. The receipt records the host observations at that time.

The consumer checks plan/host/service/endpoint/model, live identity, chronological UTC timestamps and a two-minute handoff window. A later reattach obtains a fresh receipt. The two-minute limit applies at handoff only. Routing and S05 polling check the listener PID and creation time again before sending. On endpoint failure the proxy returns 503 and records the transport error. A restarted engine needs a new attachment via AIW. No PID, receipt or filename grants a Dispatcher stop right. SQL records a separate Dispatcher session for each attachment and the same engine run identity for the same physical listener. The generated receipt and declared plan have distinct sources in the existing S04 schema.

## Owner acceptance · one short functional check per path

| Path | Check on Speedy | Expected evidence |
| --- | --- | --- |
| Caddy HTTPS `/v1/models` | Without credentials, then with each existing S02 key | 401 for absent/invalid bearer. Valid client lists both aliases. Use locally held credentials only. |
| Laptop Hermes via NemoClaw/OpenShell | Send one short request through the existing compatible endpoint to each alias, omitting explicit controls. Send a third sparring-partner request with `reasoning_effort=low` through the same brokered connection. If the CLI cannot set that field, use a one-off compatible client through that gateway binding. | SQL shows the selected gateway client ID, one Qwen target, defaults medium / none, then forwarded low. Check the actual incoming parameters for implicit client settings. |
| WSL Open WebUI / selected WSL ID | Send a short chat from the existing WSL WebUI over Caddy HTTPS `/v1`. | Successful reply and its own client ID, alias, policy mode and forwarded parameters in SQLite. |
| Windows Open WebUI / selected Windows ID | Send a short chat from the existing native WebUI via `http://127.0.0.1:8001/v1`. | Separate client ID and successful upstream status. Existing WebUI data and keys remain in use. |
| Direct Strata via Caddy | Repeat the existing protected `/strata/v1/models` check with the original gateway credential. | Native model list. This path bypasses Dispatcher and its client audit. |
| Run and observations | Open the production Speedy DB read-only in DataGrip and run [the acceptance queries](../scripts/s08_acceptance.sql). | Match the digest to the preflight. Check the listener and readiness time, both roles, all three clients and the actual override. Compare S05 native observations, including effective slots if reported. |

A native observation has its own source and time. Request defaults and outgoing JSON cannot prove that Strata applied a particular reasoning effort. A missing independently correlated engine value stays SQL NULL. Keep native requests identified by their native IDs. Comparing outputs or nearby timestamps cannot establish a per-request join.

## Roll back to S03

Use `aiw down` and wait for successful shutdown before restoring. If shutdown fails, inspect `aiw status`, `aiw ports` and `aiw logs-file dispatcher`. Leave a foreign listener with its owner. Use the handoff directory from the staged run. Verify its two originals and the current S08 source belong to this cut-over before copying. On a later host edit, review that diff before restoring.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
aiw down
$work = Join-Path $env:LOCALAPPDATA 'Llama_Dispatcher\S08'
$hostDir = Join-Path $env:LOCALAPPDATA 'AIWorkstation\services'
Copy-Item -LiteralPath "$work\native-host.before.json" -Destination "$hostDir\native-host.json" -Force
Copy-Item -LiteralPath "$work\strata-launch-approved.before.json" -Destination "$hostDir\strata-launch-approved.json" -Force
aiw host validate
aiw host render
aiw check
aiw up
aiw status
```

The restored S03 command uses its original DPAPI file, S02 registry, role JSON and Stage database. If the program checkout itself needs rollback, select its saved pre-window code HEAD and run `uv sync --frozen` while stopped, before rendering/starting. The S08 destination DB and both originals remain available. No DB replacement is part of rollback. Verify both protected model-list paths after startup. For immediate client fallback while Caddy and Strata are healthy, select the existing HTTPS base URL ending in `/strata/v1` and its original credential. Leave Caddy's authentication and service ownership in place.
