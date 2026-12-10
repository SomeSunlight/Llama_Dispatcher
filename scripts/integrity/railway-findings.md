# Issue #41 — Investigation checkpoint, 2026-12-10

## Findings (owner-run experiments, not controlled engine benchmarks)

- Long synthetic test: interrupted after approximately one hour; hundreds of requests. No observed unexpected character changes in the exact-copy tasks (some outputs hit the length cap), numerical associations or synthetic retrieval. Reverse spelling frequently failed; treat it as an auxiliary capability/variability test, not proof of inference corruption. Short diagnostic: 7 exact passes, 2 prose checks without script alerts, 4,882 reported tokens in 26 s.
- Dutch reversal A/B: 0/20 checks passed in each mode. Owner verified the actual Strata deterministic startup message for B and explicit PCIe fraction 1.00. A/B manifests alone could not establish engine state. Projection C1/C2: 0/20 in both, 420 vs 390 completion tokens; requested on/off, effective per-request state not independently verified. Neither change repaired reversal. This does not establish their effect on real prose anomalies.
- OpenRouter/Featherless, no thinking, temperature 0: Dutch and German reversal correct; Russian initially mixed Latin and Cyrillic within one word, then correct in a fresh chat. Cloud variant can solve the task; checkpoint identity and precision comparability not independently established.
- **Actual error phenotype reproduced outside Hermes** in Open WebUI with the same local IQ3_S model, using the railway article prompt below. Sparringpartner article: `inmdbst`, `历史上的`, `Stormrichtern`; subsequent notes include `required Sicherheitsabstand`, `increasedem`. Fresh agent chat: `verhindert失控`, `elektronische防滑-Regelungen`, `Triebrund`. Chinese phrases are semantically appropriate but in the wrong language. No claim about token boundaries or corruption without raw token evidence. Agent role is nominally non-thinking; effective per-request settings were not captured.
- Featherless article (no thinking, temperature 0 per owner): no observed Chinese insertions or comparably obvious malformed words in one response; unusual "Rackbahnen" and factual/arithmetic errors remain. This is a useful external comparison, not proof of a quantization defect. The locally generated articles also contain independent factual and arithmetic errors.
- Hermes, thinking and multi-turn context are not necessary for the observed phenotype. Common local components remain candidates: model/quantization, engine, sampling, Dispatcher. Raw API responses for these WebUI runs were not captured. Do not infer that deterministic mode or projection settings were identical across these UI experiments: the actual state must be verified.

## Reference workload

Use the exact public prompt in [railway.yaml](railway.yaml). One article per fresh chat, no added language guard or instruction about detecting anomalies. Report CJK/other unexpected script alerts automatically and inspect malformed Latin words and mixed-language phrases manually. Latin and Greek are allowed (physics notation); a no-alert result is not a quality pass. Factual accuracy is a separate metric. The standalone YAML requests 4096 maximum output tokens; adjust explicitly if truncation occurs. The original synthetic suite remains unchanged.

## Next controlled step

1. Keep current IQ3_S baseline and record effective engine/role/sampling/cache settings, loaded weights and ESP status. Run railway probe directly against Strata and then through Dispatcher; compare raw API response to UI, not just rendered text. One or a few repetitions; no long run until the phenomenon is understood.
2. Candidate higher-precision local comparison: Unsloth UD-Q4_K_XL, if it fits host RAM/VRAM and supported Strata setup. Keep original model available; independently verify exact files, disk space, model compatibility, and reviewed activation/rollback before changing the host. It also changes quantization method, not just bit count.
3. If useful compare the original GGUF with independent upstream llama.cpp and comparable effective settings; isolate MTP, cache and sampling individually. A single clean response does not exclude sporadic errors.

The manual UI findings are owner-provided observations; full original reports remain local, no credentials or private notes included. No cloud calls are added to the runner, no production configuration was changed.
