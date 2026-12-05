# S07 · Review a native Strata LaunchPlan

The `plan` command compiles a Dispatcher instance and ensemble into two JSON files.
`plan.json` describes one native Strata service. `strata-attach.json` routes both public
aliases to that service and can be read by the existing S03 attach adapter. Review the
files locally before considering an S08 supervisor handoff. A plan records intended
configuration. Runtime observations, process identity and SQLite history belong to their
existing owners.

## Speedy review from PowerShell

Use the existing **test checkout** with its staged, user-owned
`instances\Speedy_Win\instance.yaml` and `ensembles\3090.yaml`. Leave AIW and the running
Dispatcher online. In a clean test checkout run:

```powershell
Set-Location 'C:\Services\AI\Llama_Dispatcher-Test'
git fetch origin feature/s07-launch-plan
if ($LASTEXITCODE) { throw 'Fetch failed' }
git switch --detach FETCH_HEAD
if ($LASTEXITCODE) { throw 'Could not select the review revision' }
uv run --frozen python scripts/s07_speedy_review.py
```

The runner creates a new directory under `$HOME\Llama_Dispatcher-reviews`. It copies
only the staged identity and historical ensemble alongside the three candidate YAML files.
It reads the installed Strata terminal, compiles twice, checks both output files byte for
byte and compares the generated policy with the accepted S03 example. It then compares
the candidate with two private local files:

- AIW's `%LOCALAPPDATA%\AIWorkstation\services\native-host.json`: executable, working directory,
  server arguments and environment binding **names**. For `--parallel`, the report compares the numeric slot requests in the two argument lists. Other private argument values remain withheld.
- S03's `%LOCALAPPDATA%\Llama_Dispatcher\S03\gateway\strata-attach.json`: endpoint, credential
  reference, model IDs and request policy. This is the last generated file on disk.

Use `--instance`, `--engine-root`, `--host-file`, `--attach-file` or `--output-parent` on
the runner to select a different existing layout. The default Windows terminal is
`C:\Strata\terminal`. Choose a private output location outside a Git checkout.

| Output / exit | Meaning |
| --- | --- |
| `[PASS]` and exit 0 | The snapshot reproduced exactly and both installed declarations matched the compared fields. |
| `[PASS]` plus `[REVIEW]`, exit 1 | Compilation passed. The named local declaration differs or was unavailable. Review the reported category before accepting S07. |
| `[FAIL]`, exit 2 | Compilation or validation failed. Review the missing input or incompatible declaration. |

If the host comparison reports `AIW only` or `plan only`, the named option appears on that side. Repeated occurrences are counted. Unknown arguments are redacted. If the only difference is `--parallel (AIW: 2, plan: 1)`, AIW still requests the two-slot trial while the candidate reproduces the one-slot reference. Record this as an intentional difference for owner review. The offline comparison cannot establish the running engine's effective slots. No host edit, restart or inference test is needed for this result. Share the `[REVIEW]` line for any other difference. Keep the native JSON, AIW
configuration, generated files and machine paths local. No service restart, database
access, inference call, environment change or key is needed. To leave the review, return
to the previous test-checkout revision with `git switch -`. The printed review directory
can be retained for a later comparison. The final Services installation is a separate gate.

## Authoring and identity

The [example instance inputs](../examples/s07-speedy) are a versioned candidate for the
user-owned Speedy instance. The runner stages them in a private directory. The original
`3090.yaml` remains the llama.cpp ensemble. An optional comparison lists all four original
aliases and their actual profile names. The new ensemble binds `sparringpartner` and
`agent` to one Qwen IQ3_S service. `context_king` and `uncensored` stay inactive in this
ensemble. A proxy alias inherits the physical profile defaults and supplies its own role
policy. It never inherits another alias's role overrides.

| Owner / input | Compiled meaning |
| --- | --- |
| Instance `instance.yaml` | Existing machine GUID. Compilation requires an identity and never initializes one. |
| Optional repository `defaults/<model>.yaml` | Vendor sampling defaults selected in the profile. |
| Instance `engines/strata.yaml` | Native terminal version, endpoint, credential name, environment bindings, supported server switches and optional sampling defaults. |
| Instance profile | Native model identity, setup-generated config filename, required capabilities and optional request defaults. |
| Instance ensemble | One physical profile and zero or more aliases to it. Per-role overrides have highest sampling precedence. |
| Operator-supplied roots | Installed terminal, native JSON directory and expected model root. Absolute machine paths appear only in the compiled local plan. |
| Strata | Native engine arguments, weights, MTP, tokenizer, vision, saved tuning and future native options. |
| AIW / S02 | Process lifecycle, OS environment and clients' permitted request overrides remain with the supervisor and authentication layer. |

The registered adapter targets terminal release **0.2.24**. Speedy's v0.1.72 number
identifies the native engine. The compiler reads the terminal version declaration without
importing or invoking the installed code. It checks the server entry point, interpreter,
engine, pack, weights, tokenizer vocabulary and referenced vision/profile/control-vector
files for the selected native layout. For Qwen Flash-Next, the native `--mtp` argument
names a runtime directory (typically `mtp/rt`). Setup may retain that path for later use
with MTP disabled or DFlash2 selected. The offline check does not select a drafter. The Speedy profile requires a declared 131072-token
context and vision resources. Verified files and configured context alone cannot establish
effective features, GPU state, parallelism or throughput. The Speedy engine declaration explicitly requests Parallel 1 with `parallel: 1`. An instance can omit this key to leave the saved native configuration in control, or supply an integer from 1 to 1024. The adapter checks the terminal's conflict with explicit native `--batch` or `--slots` arguments.
The candidate preserves `high` for the sparring partner and `none` for the agent. The
owner's planned switch to `medium` belongs to S08.

## Preview, publish and check

From the test checkout, substitute the **review instance path printed by the runner**,
which is the `Speedy_Win` child of the new review directory:

```powershell
$review = 'C:\path\to\S07-review'
$intent = Join-Path $review 'Speedy_Win'
$planArgs = @('src/dispatcher.py', 'plan', '--instance', $intent,
              '--ensemble', 'strata-roles', '--legacy-ensemble', '3090',
              '--engine-root', 'C:\Strata\terminal')
uv run --frozen python @planArgs
uv run --frozen python @planArgs --check (Join-Path $review 'snapshot')
```

A name such as `--instance Speedy_Win` selects the project's `instances/Speedy_Win`.
Supply `--data-root` for a native JSON directory outside the terminal. Native paths
are resolved according to the installed server's working directory rules. The default
model root is the configured weights' parent. An explicit `--model-root` validates that
the GGUF lies under that directory. Root changes are visible in the plan digest.

Preview writes to stdout. `--snapshot <new-directory>` compiles twice and publishes both
files together with a no-replace directory rename on Windows or Linux. Its parent must
exist. `--check <existing-directory>` recompiles without writing and returns 0 for a byte
match, 1 for drift (with affected field paths), or 2 for invalid/unavailable input.
Inspect the new preview when a field changes. Keep the old snapshot for comparison.

The native argv is an ordered array using the installed Python, `serve/server.py`,
`--engine strata`, the original `--config` path, explicit host/port and selected native
server switches. The compiler includes SHA-256 hashes of the authored files, exact native
JSON bytes, adjacent shared settings when present, native engine executable, terminal version source and server entry
point. This preserves unknown native options by reference without copying arbitrary private
fields. The plan also binds the generated attach JSON by hash. Its own digest covers sorted
UTF-8 JSON with a final LF, excluding the digest field itself. It identifies a local plan,
including its machine and resolved paths. It does not attest model weight contents, the
entire installed package, external tuning stores or a running process. Recheck the snapshot
against the installed inputs before any separately authorized handoff.

See the [runtime ownership contract](runtime-ownership-contract.md),
[qualified upstream server](https://github.com/Niko1221/Strata/blob/v0.2.24/terminal/serve/server.py)
and [S07 issue](https://github.com/SomeSunlight/Llama_Dispatcher/issues/15).
