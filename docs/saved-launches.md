# Inference from saved launches

## One-time machine setup

On an installed Windows AIW host choose **6 → i** to create
`runtime.local.yaml` once and open it. **6 → e** reopens the existing file.
Standalone users can copy `runtime.example.yaml` beside the Dispatcher README
as `runtime.local.yaml`. Run `uv run src/dispatcher.py runtime` to inspect local paths.
Set `llama_cpp.model_root` and the absolute directory for each entry under
`llama_cpp.builds`. Check that the example stable directory actually contains
the installed binaries. Choose a key with `default_build`. This file stays
outside Git and outside all instances. Direct legacy commands still work.

## Create a launch

In AIW choose **5 Inference → 1**, enter `daily_llama_cpp` and choose the existing
llama.cpp ensemble by number. Only `launches/daily_llama_cpp.yaml` opens for editing.
Use a distinct name such as `daily_strata` for the second launch. Both use the
same directory. The filename is a label. The referenced ensemble selects the backend.

AIW reads `instance` from the original host snapshot's `plan.json` and passes
`--instance` automatically. The menu shows the instance directory name.
For example, `--instance Lab` looks in `instances/Lab/launches/`. Leave the
instance out of both the launch YAML and the local runtime catalog.

Start by inheriting the ensemble and profile settings.

```yaml
mode: serve
ensemble: "3090"
```

Omit `build` to follow the local default. Explicit binary and model arguments
take precedence, followed by LLAMA_MODEL_ROOT for models. Keep machine paths
out of portable YAML. For Strata, use `installation: stable` or omit it for
`strata.default_installation`. Each named entry in `strata.installations` has
`terminal`, `data_root` (native JSON directory) and `model_root`. The native
JSON still owns the engine path. The initial values come from the original
host snapshot. Approved invocations use explicit paths. A different Terminal
or engine requires the existing AIW maintenance review before managed use.
A catalog change alone never authorizes a new binary.

The ensemble defines roles, the profiles define models and the launch selects
what to run. Edits to shared sources affect all future selections using them.
AIW applies the permitted aliases and private loopback router in memory.
Save and close the launch, review the preview, then press **s** to request
activation. For daily use choose **1 → L** in AIW and select a launch.
Use this after editing a launch, its dependencies or installation paths.
**1 → 1** reuses the current selection. **1 → S** saves the running version
after client testing. **1 → D** restores the saved version.

Alternatively copy one [example](../examples/launches) to
`instances/Lab/launches/` and replace its references with existing names.
Each YAML file is one invocation. Its filename without .yaml is the name.
Keep local roots, environment values and secrets out of launches.

```sh
uv run src/dispatcher.py inference --instance Lab --bin-dir /opt/llama --model-root /models
uv run src/dispatcher.py launch llama-long-context --instance Lab --bin-dir /opt/llama --model-root /models --preview -c 8192
```

Enter a number for the pending preview. Choose **e** to edit or **c** to copy,
then select a file number. Update its parent's reference.
Use VISUAL or EDITOR to choose the editor. **n** creates a launch from an ensemble,
**r** rescans. Press **a** in a preview for the selected launch only.
From the list, **a** lets you choose a launch type first.

For llama.cpp ensembles, `options` accepts only `models-max`, `threads-http`
and `timeout`. Set context and parallelism in the referenced model profiles.
For Strata, `parallel` is the only direct server override. Context, vision
and MTP require setup. See the Strata instructions below.

Review the native arguments, sources, sampling policies and overrides.
Standalone status is unknown outside the foreground process. Omit
`--preview` to run llama.cpp and use Ctrl+C to stop foreground Serve.
Direct profiles have no proxy aliases. For managed clients use an ensemble.

## Add a local model or quantization

Copy a profile, change the model reference and copy the ensemble and launch.
Keep your existing aliases and role policy. For example, the following files
use an existing engine named cuda and a GGUF under the supplied model root.

```yaml
# profiles/llama-q4.yaml
defaults: {engine: cuda}
common:
  model: "${LLAMA_MODEL_ROOT}/local-q4.gguf"
serve: {ctx-size: 8192}
```

```yaml
# ensembles/llama-daily.yaml
defaults: {engine: cuda}
engine: {host: 127.0.0.1, port: 18041}
models:
  - {alias: sparringpartner, profile: llama-q4, sampling: {temperature: 0.3}}
  - {alias: agent, profile: llama-q4, target: sparringpartner, sampling: {temperature: 0}}
```

The legacy compiler applies model defaults, engine, profile and ensemble
entries in order. Launch options act as saved CLI overrides. A supported
one-off CLI flag wins. Router options affect the router only. Set model
context in the referenced profile. Bench and Eval need a profile. Eval
requires an existing dataset relative to the instance directory. Existing
direct commands keep their working-directory rules and wider native flag
support. Native help describes the installed binary, which may differ from
the portable subset. Preview never runs the binary.

## Strata

Use the [S07 example](../examples/s07-speedy) and pass `--engine-root`
for Terminal 0.2.24, optionally `--data-root` for setup JSON and
`--native-models` for the GGUF root. A launch preset saves setup choices.
An operator profile layers server settings on a setup-generated run config.
Use native tools to inspect them on the local host. Keep output private.

```sh
strata launch --list-presets
strata launch --preset "Example" --plan
strata profile show NAME --effective --output json
strata serve --profile /path/to/run.json --plan --output json
```

[Terminal launch](https://github.com/Niko1221/Strata/blob/v0.2.24/docs/TERMINAL_LAUNCH.md)
plans can query the feed and do not provide the reviewed JSON handoff.
Only the explicit parameters action invokes native discovery. The optional
help uses the selected host Terminal's Python and `strata.py` or the installed
CLI in its virtual environment. If the lookup fails, check the Terminal path
in AIW menu 6. You can still browse the launch. Use
[setup](https://github.com/Niko1221/Strata/blob/v0.2.24/docs/TERMINAL_QUICKSTART.md)
in a separate candidate after review. Reference its filename and model_name
as native_config and native_model in a copied Dispatcher profile. Never
replace approved JSON. Copy requirements deliberately before changing
context or vision. Quote on/off. Remove setup requests (context, vision,
mtp) once prepared and verify the configured result. Only parallel is
a qualified server override. AIW owns start and stop. Never run a second
supervisor. Use **Previous** in AIW to return to the last approved selection.

Offline compiler fixtures cover all four llama.cpp forms and Terminal
0.2.24. Installed binary behavior, real readiness, client policy and the
Windows round trip require operator acceptance during an agreed service interruption.

The [Windows integration](https://github.com/SomeSunlight/ai-workstation/pull/99)
freezes reviewed instance YAML separately from the live metrics directory.
The launch digest is verified before startup. Managed llama.cpp checks the
listening child on health and inference requests, restricts access to the
configured aliases and leaves lifecycle operations to AIW.
