# Inference integrity probe — Issue #41

This opt-in tool is not part of Dispatcher execution, instances, telemetry or
the AIW lifecycle. It sends synthetic prompts to an already running loopback
OpenAI-compatible endpoint. There are no new dependencies. Use the existing
locked uv environment. A YAML file describes the cases and explicitly requested
settings, not production defaults. Do not put private notes or keys in it.

## Test case origins

| Source | Actual test data | Use |
| --- | --- | --- |
| **EXECUTE (published benchmark)** | [Exact original inputs and labels](fixtures/execute-spell-inverse.yaml) | 20 cases, four languages; pinned upstream commit, file and row for every example |
| Dispatcher #41 (own fixtures) | [suite.yaml](suite.yaml) | Multilingual copy, reversal, associations, Logseq, prose and synthetic retrieval |
| LCB / RULER | Research links below | Inspiration only; no official LCB or RULER results |

## Operator review

From the reviewed Git checkout (owner's usual path
`C:\llama.cpp\Llama_Dispatcher`; use a separate checkout/worktree if the existing
one is serving production):

```powershell
uv sync --frozen
uv run --frozen python scripts/integrity/run.py --list
uv run --frozen python scripts/integrity/run.py dispatcher --quick
uv run --frozen python scripts/integrity/run.py strata --quick
```

### First diagnose, then verify

Start with a short A/B comparison, not the long stability run:

```powershell
uv run --frozen python scripts/integrity/run.py strata --diagnostic --out "$HOME/Integrity-A-short"
# After restarting Strata with the intended alternate mode:
uv run --frozen python scripts/integrity/run.py strata --diagnostic --out "$HOME/Integrity-B-short"
```

The YAML diagnostic profile selects nine requests, once, nonstreaming, with
a 768-token cap per answer, and stops after three failed checks. It focuses on
copying, signed numbers, Logseq, retrieval, prose and two EXECUTE examples;
word reversal is excluded because its systematic task errors swamp diagnosis.
Use `--stop-after 0` to force the same complete workload in both modes.
Progress is printed before and after each request, including the planned
count and elapsed time. Failed outcomes are red in supported interactive
terminals (plain text when redirected or NO_COLOR is set). Ctrl+C preserves completed rows and writes a partial
summary with its status. A client-side deterministic environment setting is
recorded as intent only, not proof of effective engine state. Confirm the
actual mode in the native startup log. A clean short run does not establish
long-run stability.

### Isolate the experimental speed projection

On Strata terminal v0.2.24, a loaded speed-projection control vector can be
enabled or disabled per request using the boolean API field
`experimental_speed_projection`. Compare on and off on the **same running
engine** (keep deterministic mode, model, cache policy and other settings
fixed). No production configuration edit, restart, or approval change:

```powershell
uv run --frozen python scripts/integrity/run.py strata --quick --case reverse-nl --repeat 10 --speed-projection on --out "$HOME/Integrity-C-on"
uv run --frozen python scripts/integrity/run.py strata --quick --case reverse-nl --repeat 10 --speed-projection off --out "$HOME/Integrity-C-off"
```

The flag is restricted to the direct Strata target; it overrides the optional
boolean in the suite's sampling configuration. If omitted, the old request
behavior is preserved. The console and manifest record the requested value,
not independently verified engine state. Verify ESP/stock in Strata Monitor,
as documented in [Strata v0.2.24 DETAILS](https://github.com/Niko1221/Strata/blob/v0.2.24/docs/DETAILS.md#experimental-speed-projection-experimental-off-by-default).
Switching can clear the conversation cache; compare cold and subsequent
answers separately. The projection changes model representations; do not
treat it as a numerically exact optimization. Reverse spelling alone is not
a model integrity verdict.

Omit `--quick` for three repetitions, streaming and nonstreaming.
Only after troubleshooting, for the sustained workload use:

```powershell
uv run --frozen python scripts/integrity/run.py dispatcher --long
uv run --frozen python scripts/integrity/run.py strata --long --repeat 20
```

Long mode includes the original cases plus generated multilingual variants:
96 numbered copy lines with signed numbers, 40 indexed reverse-word groups,
1,000-word prose requests and retrieval from 500/2,000 lines. Defaults: ten
repetitions, both stream modes, 4,096 maximum generation tokens. Configure
the sizes and repeats in `suite.yaml`; allow sufficient engine context (e.g.
64K for the longest prompts), not the short 8K upstream smoke context.
The summary reports token totals only where the API returned usage, including
coverage per field. Missing usage is not zero. These are sequential sustained
requests, not a concurrency experiment. Add
`--case reverse-de` for a narrow rerun. The Dispatcher endpoint defaults to 8001,
Strata 8080, isolated upstream 18041. Existing keys are read from process
environment (names in YAML) or prompted securely once per command. No key in
YAML or command lines. Use a separate private config via `--config PATH` if
necessary; do not commit local changes or secrets. Check the Dispatcher preview
against direct settings; the agent sampling values are *test intent*, not a
replacement for instance policy.

Reports under `%LOCALAPPDATA%\Llama_Dispatcher\integrity` are never committed:
manifest (Git revision, cases and requested settings), JSONL (input, expected,
actual, raw response and reasoning), CSV (Excel-safe; JSONL is authoritative),
summary JSON (counts per case, stream and stage). Failed checks return exit 1
after all cases. Free prose without unexpected script is unscored; this is not
language identification, so English intrusions into Dutch may go undetected.
Exact text and mappings are strict; reverse stage two uses actual stage one and
must recover the original, but stage one must also match its own computed
reference. HTTP/parse/truncation are separate from semantic mismatches. No
inference on real Logseq data.

## Realistic reference: railway article

See [investigation checkpoint](railway-findings.md) for the owner observations and limitations.
Run only this standalone public prompt, without changing the original suite:

```powershell
uv run --frozen python scripts/integrity/run.py strata --config scripts/integrity/railway.yaml --quick --out "$HOME/Integrity-railway-strata"
uv run --frozen python scripts/integrity/run.py dispatcher --config scripts/integrity/railway.yaml --quick --out "$HOME/Integrity-railway-dispatcher"
```

The direct and Dispatcher roles may apply different sampling defaults; check the
preview, native engine state and logs. Use the exact same prompt in fresh UI
chats for manual comparisons. A requested 4096-token output cap is explicit.
Greek symbols are allowed for physics; CJK in German prose is a script alert.
Manually inspect Latin-script anomalies and separate factual errors. No external
endpoint is added. Do not interpret unscored prose as a pass.

## Independent upstream installation (PowerShell 7)

```powershell
.\scripts\integrity\Install-Upstream.ps1 -Preview
.\scripts\integrity\Install-Upstream.ps1
```

Default root `C:\Services\AI\server`; scans existing server_NN names, selects
highest plus one, e.g. `server_08_CUDA_12_4_b12345` (illustrative tag).
Latest official release at execution time, optional `-Tag`, `-Cuda` and
`-Root`. Verifies official archive digests, version and CUDA device discovery.
Archives and install receipt retained; on failure the unique stage is retained
rather than deleting anything. Never changes PATH, instance YAML, services,
or old binaries. No automatic activation. Windows live test pending.

After testing Strata, deliberately stop the AIW stack in a maintenance window,
check `aiw ports` and `nvidia-smi`, then start the new binary manually with the
original compatible GGUF (not a Strata pack). Record the actual release, GGUF
shard hashes, effective context, cache types, GPU/CPU placement, reasoning and
speculation settings. Consult the downloaded binary's --help; use the same
template and comparable settings where feasible. Start on loopback port 18041
with alias issue41, one slot and no speculation, then:

```powershell
uv run --frozen python scripts/integrity/run.py upstream
```

Stop only the manual upstream process, restore AIW with `aiw up` and verify
status. Never load both models on the same GPU simultaneously. The comparison
is not controlled until provenance and effective settings match. Context/cache
and MTP changes are separate owner-approved experiments, not probe behavior.

## Research and reuse

- [LCB](https://github.com/Cohere-Labs-Community/language-confusion): multilingual
  language confusion; script alarms are deliberately a much smaller proxy.
- [EXECUTE](https://github.com/Leukas/EXECUTE/tree/55af035613a30ef7530c27a175ad252b309b7ef7):
  20 selected original inverse-spelling examples in the separately linked fixture; adapted prompts,
  not published benchmark scoring.
- [RULER](https://github.com/NVIDIA/RULER): long-context retrieval methodology;
  this suite includes a small synthetic retrieval fixture, not the official suite.
- [Strata details](https://github.com/Niko1221/Strata/blob/main/docs/DETAILS.md):
  differing IQ kernel rounding and adaptive paths; verify installed flags before
  running controlled MTP/cache/kernel experiments.
- [Strata #5705](https://github.com/Niko1221/Strata/issues/5705):
  similar reported Hermes/Qwen symptoms, not a confirmed cause.

The initial probe is sequential; actual concurrency, deterministic
mock end-to-end transport tests through Dispatcher, full LCB/RULER, larger context
sweeps and calibrated error rates remain follow-ups if the baseline warrants
them. No proof of token corruption or real Speedy reproduction yet.
