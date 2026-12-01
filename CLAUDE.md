# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

**MONIKA** is a holographic avatar assistant that runs 100% locally. The repo contains **Módulo A**, text emotion detection and the primary module for the class project. Since **2026-10-16 Módulo A is out of the runtime pipeline**: the LLM perceives the user's emotion itself and reflects it in its reply, and the assistant's own emotion comes from inline LLM tags (see below). Módulo A stays as the class-project/paper artefact. Future module B (lip sync) is designed but not yet implemented; Módulo C (voice emotion) is on hold since 2026-10-01 (see native multimodal input below).

## Running the demo

```bash
cd "Modulo A"
python demo_emotion_detector.py
```

Prerequisites: `onnx/emotion_detector_int8.onnx`, `onnx/tokenizer/`, and `data/collapse_schema.json` must exist (produced by Notebooks 01–03).

Dependencies: `onnxruntime`, `transformers`, `numpy`

## Reproducing the ML pipeline

The three Jupyter notebooks in `Modulo A/` must be run in order:

1. **`01_goemotions_data_pipeline.ipynb`** — downloads GoEmotions from HuggingFace, applies the 28→10 class collapse schema, generates EDA figures (fig01–fig05) and data artefacts in `data/`
2. **`02_distilbert_finetuning.ipynb`** — fine-tunes DistilBERT (or multilingual/XLM-RoBERTa variants), saves checkpoints to `models/{run_name}/`. Set `SMOKE_TEST = True` for a quick pipeline check (256 train / 64 val samples).
3. **`03_onnx_export_and_inference.ipynb`** — exports the best checkpoint to ONNX FP32, then quantises to INT8; benchmarks latency; writes `onnx/` artefacts and figures fig09–fig11.

All seeds fixed at `SEED = 42`.

## Architecture decision (2026-10-16): Módulo A leaves the pipeline

The LLM perceives the user's emotion (text or voice) and reflects it in its own emotion tags and wording; no
separate classifier and no user-emotion event. `format_user_message(text, *, lang=None)` no longer injects the user
emotion. Measured in `evals/user_emotion/run.py` (same 60 scenarios): LLM 92% pooled / 90% test_final vs Módulo A
68% / 65%. That eval asks for a `<user:class>` tag only as a way to measure (`user_tag_rule` in the script).
**2026-10-17: the `<user:…>` tag was removed from production** (it was live for one day): no module consumed it,
the avatar/TTS use the assistant emotion. Re-run of the tag eval without it: plausible 89.4%, mixed-with-change 100%,
TTFT 49 ms, and a user-typed `<anger>` no longer steers the reply (README §4.5). Note: `classify()` in the Módulo A
demo can return None on long texts (README §4.1), not fixed.
The section below is the previous (2026-09-30) decision, kept for context.

## Architecture decision (2026-09-30): Módulo A → user emotion

`README.md` is the architecture source of truth (§4.1 and §4.5). `Documentacion/Arquitectura_Asistente_Holografico_v5.docx`
is generated from it (the v4 .docx is historical). Handoff for other sessions/LLMs:
`Documentacion/HANDOFF_ARQUITECTURA_2026-09-30.md`.

- **Assistant emotion** now comes from **inline tags emitted by the LLM**
  (`<joy> text… <neutral> text…`, optional `<joy:0.6>` intensity). A deterministic
  **Emotion Tag Parser** (`src/monika/emotion/tag_parser.py`) strips the tags, sends clean text segments +
  emotion to the TTS, and emits an `EmotionEvent` to the Avatar Controller on each change.
  The repertoire lives in `config/emotions.json` (description for the system prompt,
  aliases, avatar preset, TTS params). Adding an emotion needs no retraining, only
  avatar/TTS assets.
- **Módulo A** now classifies the **user's text** (typed or STT). Its output goes to the LLM
  as context and to the Avatar Controller for empathic reactions. The interface is
  `detector.classify(text) -> EmotionEvent` (≡ `push(text)` + `flush()`; implemented in
  `demo_emotion_detector.py`). push/flush stays for streaming STT or as a fallback when the LLM emits no
  tags. The personality `logit_bias` system is no longer needed in the pipeline.
- Common `EmotionEvent`: `{"emotion", "confidence", "timestamp_ms", "source"}` with
  `source ∈ {assistant_tag, user_text, user_voice}`.

The model, eval and paper numbers below are unchanged; only the module's place in the pipeline moved.

## Emotion tags (src/)

`src/monika/emotion/`: `EmotionTagParser` (`feed(chunk)`/`finish()`, callbacks `on_emotion`/`on_segment`),
`Repertoire.load()` (reads `config/emotions.json`, override with `MONIKA_EMOTIONS_CONFIG`),
`build_emotion_instructions(rep)` (system-prompt block), `EmotionEvent` (common contract). Stdlib only.
Tests: `python -m unittest discover -s tests` from the repo root.

## Local LLM, in-process (src/monika/llm/, README §4.6)

Decision 2026-10-01: the LLM runs **inside the MONIKA process** via llama-cpp-python (Vulkan backend),
no server and no port. The project rule is the 3 pillars: user-data security, speed, response quality.
`LocalLLM(LLMConfig.load(), Repertoire.load()).stream(messages)` yields text without `<think>` blocks
and, with `use_grammar`, constrains sampling with the GBNF from `monika.emotion.build_tag_grammar`
(guaranteed tag format). Config `config/llm.json` (`model_path` empty until chosen; override
`MONIKA_LLM_MODEL_PATH`, `MONIKA_LLM_CONFIG`). Prompt: `build_system_prompt(persona, rep)`,
`format_user_message(text, lang=…)` (per-turn language only).
Eval: `~/.venvs/MONIKA/bin/python evals/tag_adherence/run.py --model-path <x.gguf> [--runs 3] [--no-grammar]`.
**Model pin (2026-11-28, Artifact 3 condition C1):** `config/llm.json` points at Gemma 4 E4B Q4_0 + mmproj in
`/mnt/hdd/models`; before opening any GGUF, `LocalLLM` checks its SHA-256 against `pinned_sha256` (keyed by file name)
and the installed llama-cpp-python against `llama_cpp_version`, raising `ModelIntegrityError` otherwise. Unpinned files
are refused while `require_pinned` is true (`evals/tag_adherence/run.py --allow-unpinned` for candidate models). Cost ~3 s
per start. Changing model/runtime = update the pin + re-run evals (C2).
`warmup` (default on) runs a tiny generation at load: Vulkan compiles shaders on first use (~20 s),
so without it the user's first message would pay that cost.

**Environment** (`~/.venvs/MONIKA`, Python 3.14): Módulo A deps + `llama-cpp-python==0.3.36` built with
Vulkan, no sudo. Recipe: Vulkan-Headers v1.4.357 and SPIRV-Headers vulkan-sdk-1.4.357.0 installed into
`/mnt/hdd/build/prefix`, then
`VULKAN_SDK=/mnt/hdd/build/prefix TMPDIR=<ext4 dir> pip install llama-cpp-python==0.3.36
 --config-settings=build-dir=<ext4 dir> --config-settings=cmake.define.GGML_VULKAN=ON
 --config-settings=cmake.define.SPIRV-Headers_DIR=/mnt/hdd/build/prefix/share/cmake/SPIRV-Headers`.
Gotchas: `/mnt/hdd` is **exFAT** (no symlinks), so build dirs must be on `/` (ext4); store GGUF models on
`/mnt/hdd/models` (`/` is ~98% full), but loading from that HDD is slow (~20 s). Plain `CMAKE_ARGS` did
not reach the Vulkan subproject; use `--config-settings`. Do not use globbing in zsh (`rm tmp/*` errors when empty).

## Native multimodal input (README §4.7)

Decision 2026-10-01: user voice, images and video go **straight into the LLM** (Gemma 4 E4B native audio ≤30 s,
image, video as 1 fps frames) instead of separate STT / Módulo C / vision modules. Needs the separate projector
`mmproj-gemma-4-E4B-it-Q8_0.gguf` (ggml-org, in `/mnt/hdd/models`) via `Gemma4ChatHandler`, and **`flash_attn=True`**
(without it the vision encoder OOMs on a 2.35 GB allocation). Probe: `evals/multimodal/run.py`.
In `src/` (2026-10-16): `mmproj_path` + `flash_attn` in `config/llm.json` (env `MONIKA_LLM_MMPROJ_PATH`);
`user_content(text, images=[...], audio=[...])` from `monika.llm` builds the message (WAV ≤30 s); warmup covers
text/image/audio (`warmup_by_modality`). Gotcha: llama-cpp-python's `MTMDChatHandler` clears the KV cache on every
call (+190 ms TTFT), so `LlamaCppBackend._create` sends text-only turns through the plain text handler and clears the KV
once after a media turn. Tag eval re-run with flash_attn + mmproj: same quality, TTFT p50 59 ms.
Real-voice eval (2026-11-28, `evals/voice_real/`, FLEURS EN/ES + RAVDESS, data in `/mnt/hdd/datasets`, prepare with
`prepare.py --data-dir`): with voice and no text, replies to English speech come out in Spanish 93% of the time; an LLM
language-ID pre-step + `[idioma: …]` + "Reply in English."/"Responde en español." gives 100%/100% at ~250 ms extra. Implemented
2026-11-28: `LocalLLM.detect_language(audio_parts)` + `format_user_message(text, lang=…, remind=True)`; both demos use it
only for voice-only turns (text turns keep `guess_lang`); validated end-to-end with the production functions. Emotion from tone alone is weak: 25% vs 14% chance (neutral 96%, anger/sadness/disgust 0%), so voice emotion comes
from content. Open: VAD, Spanish real-voice emotion, video in src/.
Live demo of the whole pipeline: `~/.venvs/MONIKA/bin/python demo_monika.py --model-path <x.gguf> [--mmproj <mmproj.gguf>]`
(`/imagen <ruta> [texto]`, `/audio <ruta.wav> [texto]` in the chat).
Real-time test UI (browser, mic push-to-talk or energy-VAD hands-free, image, optional local browser voice):
`~/.venvs/MONIKA/bin/python demo_live/server.py --model-path <x.gguf> --mmproj <mmproj.gguf>` → http://127.0.0.1:8765.
Dev tool only (production opens no ports): loopback only, Host/Origin checked, nothing written to disk.
**TTS + avatar (2026-11-30, README §4.8):** `src/monika/tts/` (`LocalTTS(TTSConfig.load()).synthesize(text, lang, tts)`,
Piper in-process, voices in `/mnt/hdd/models/piper`, SHA-256 pinned in `config/tts.json`; speed → length_scale, pitch
ignored; ~60–140 ms per sentence). `demo_live` synthesizes each parser segment in a worker thread (`Speaker`) and
streams `speech` events; the page (`demo_live/static/avatar.js`, Three.js r187 + three-vrm 3.6 vendored in
`demo_live/vendor/`, CSP self-only) draws a procedural hologram (bloom, emotion colour/face, mouth = audio RMS),
switches emotion when its clip starts (min_hold_ms), has presentation (P) and Pepper's-ghost pyramid (H) modes, and
loads a `.vrm` (file picker/drag-drop or `--vrm <file>`; VRM styles holo/natural via injected MeshBasicMaterial shader, emotion poses, framing close/medium/full with F; normalized hips bone has a rest offset, add to it). The demo character is `Avatars/Monika_demo.vrm` (original, made by the user in VRoid Studio, VRM 1.0, licence
`onlyAuthor`/`personalNonProfit`, versioned on purpose); full-body/pyramid framing fits the measured model top, not the head bone.
Demo staging (README §4.8): intro overlay → `stage.materialize()` (bottom-up reveal via `uReveal` in the holo shader; returns
a promise) → wave + greeting from `demo_live/static/guion.json` through `/api/say` (fixed tagged text, parser + TTS, no LLM,
not in history). Gestures live in `GESTURES` in avatar.js (normalized-bone Euler targets, right arm: z+ down, x− forward,
lower-arm y+ bends elbow forward; left = mirror); emotion change triggers one, `think` is held while thinking. Mic RMS →
`stage.setUserLevel` while recording. Headless SwiftShader runs ~5 fps and dt is capped at 0.05 s, so timed animations
look ~4× slower in Playwright tests.
**Voices, personality, tools (2026-11-30, README §4.8–4.10):** `voice_options` in config/tts.json (default Piper
es_AR-daniela, chosen by ear); Kokoro/Chatterbox run in `src/monika/tts/worker.py` under the uv Python 3.12 with
PYTHONPATH=/mnt/hdd/venvs/tts-lib (pip --target: exFAT has no symlinks, so venv/uv cache fail there; setuptools<81 for
Perth's pkg_resources). Personality: `Personality`/`Mood` in src/monika/llm/personality.py, presets in
config/personality.json, mood reminder goes in the user message (keeps system-prompt cache). Tools: src/monika/tools/
(allowlisted keyless HTTPS GETs, query ≤80 chars, sanitized, never stored in history) + `LocalLLM.route_tool` (GBNF
`ninguna | tool|q`); only with the demo's Internet toggle. Persona/character changed the production prompt: re-run C2 evals. First audio ≈ 0.6 s after send. Cold start from the HDD ≈ 100 s.
Headless check used Playwright + SwiftShader from the scratchpad (not part of the repo).

## Módulo A implementation

The module exposes a **streaming push/flush interface**:

```python
detector.push(chunk: str)   # non-blocking; accumulates text
detector.flush()            # signals end of LLM turn; forces inference
detector.on_emotion(cb)     # register callback for EmotionEvent
```

`EmotionEvent` carries `{"emotion": str, "confidence": float, "timestamp_ms": float}` (plus `source`, default `user_text`). It was originally broadcast to the Avatar Controller and TTS Engine; see the architecture decision above for its new consumers.

Inference is triggered when the buffer reaches `min_tokens` (default 64 from demo, 128 from `detector_config.json`) near a sentence boundary, or `2 × min_tokens` regardless. A **probability EMA** (`ema_alpha = 0.40`) smooths successive predictions within a turn. A **`confidence_floor`** (0.65) suppresses low-confidence mid-turn emissions; `flush()` always emits regardless of confidence.

The `EmotionDetector` class lives in `demo_emotion_detector.py` (there is no separate `emotion_detector.py` yet).

**Personality system (legacy)**: `set_personality(thresholds, logit_bias)` adjusts logits before softmax per-class without retraining. It was built for the distribution shift of classifying assistant-generated text, a role that no longer exists. The demo's personality presets date from that period. Per-class thresholds are **not** applied in production: `detector_config.json` ships `thresholds: {}`. The old `disgust`=0.68 threshold belonged to the English-only baseline.

**User-emotion injection (obsolete since 2026-10-16)**: Módulo A's emotion was injected into the LLM context only if `confidence ≥ confidence_floor` (0.65) and it was not `neutral`.

## Emotion class schema

10 final classes collapsed from 28 GoEmotions originals (schema in `data/collapse_schema.json`):

| Final class | Source GoEmotions labels |
|-------------|--------------------------|
| joy | joy, amusement, excitement |
| love | love, caring, gratitude |
| admiration | admiration, approval, pride |
| optimism | optimism, relief, desire |
| curiosity | curiosity, realization, surprise, confusion |
| sadness | sadness, grief, remorse, disappointment |
| anger | anger, annoyance, disapproval |
| disgust | disgust |
| fear | fear, nervousness, embarrassment |
| neutral | neutral |

## Trained models

Four model variants have been trained. The active production model is `Modulo A/onnx/`:

| Directory | Base model | Dataset | Notes |
|---|---|---|---|
| `Modulo A/onnx/` | `distilbert-base-multilingual-cased` | EN + ES | **Active** (run `..._20260612_003247`) — test F1-macro 0.544, 6 capas (FP32 ~7–17 ms p50) |
| `Modulo A/experiments/xlm_roberta/onnx/` | `xlm-roberta-base` | EN only | Older XLM-RoBERTa export |
| `Modulo A/experiments/multilingual/onnx/` | `distilbert-base-multilingual-cased` | EN + ES | 6-layer variant |
| `Modulo A/experiments/distilbert_en/onnx/` | `distilbert-base-uncased` | EN only | English-only baseline |

Each `onnx` directory contains `fp32/model.onnx`, `emotion_detector_int8.onnx`, `tokenizer/`, `detector_config.json`, and `benchmark_results.json`; each variant under `experiments/` also has its `figures/`. `experiments/` is gitignored (regenerable from the notebooks). **`detector_config.json` now includes `source_run`** — the exact training run name the ONNX was exported from.

`Modulo A/models/` kept runs (weights gitignored, only reports versioned): `distilbert-base-multilingual-cased_full_20260612_003247` (**source of the active ONNX**, test F1-macro 0.544), `xlm-roberta-base_full_20260503_110020` (previous active), `distilbert-base-multilingual-cased_full_20260503_042923` (test F1-macro 0.534), and `full_20260502_003740` (best English-only, 0.558). New training runs are gitignored by default.

To change the active model: set `RUN_NAME` in cell 5 of Notebook 03 to the desired run name (listed when the cell runs), then re-execute the notebook. The export overwrites `Modulo A/onnx/`.

**Known limitation**: GoEmotions is English Reddit data. The ES training set is machine-translated (`mrm8488/go_emotions-es-mt`), so Spanish accuracy is lower than English despite bilingual training.

## Latency benchmarks (CPU, INT8)

Single forward pass, dynamic padding (NB03 cell 12 / `eval_active_model.py`):

| Sequence length | INT8 p50 | INT8 p95 | FP32 p50 | FP32 p95 |
|-----------------|----------|----------|----------|----------|
| 16 tokens | ~1.7 ms | ~2.5 ms | ~6.9 ms | ~8.2 ms |
| 128 tokens | ~5.2 ms | ~6.0 ms | ~15.6 ms | ~16.9 ms |

INT8 is ~3.0–4.1× faster than FP32 on CPU. End-to-end detector (push→emit) p95:
INT8 ~3.1 ms, FP32 ~9.6 ms — both far under the 80 ms real-time target. GPU via
`CUDAExecutionProvider` is used automatically when available.

## Manual eval validation (active model)

The active model is validated end-to-end (streaming push/flush) on the manual
eval set `data/eval_scenarios.json` — **60 scenarios = 10 emotions × 2 langs × 3
lengths**, split **dev (40) / test_final (20)**. Run it with:

```bash
cd "Modulo A"
~/.venvs/MONIKA/bin/python eval_active_model.py
```

The script reuses the production `EmotionDetector` (no notebook needed), enforces
split discipline (hyperparam sweep on `dev` only; `test_final` measured once with
the locked config), also validates the FP32 reference and benchmarks inference
latency (NB03 methodology), and writes `data/eval_results_<run>.json` +
`figures/fig13_eval_active_model.png/pdf` (accuracy) +
`figures/fig14_eval_fp32_vs_int8.png/pdf` (quantization cost + latency).

> ⚠️ **Latency is not deterministic** (wall-clock; varies with CPU load) while
> accuracy is. A full re-run **overwrites the latency numbers** the paper and this
> file cite. To regenerate fig13/fig14 (e.g. for the paper) **without** re-measuring,
> use `python eval_active_model.py --render-only` — it re-plots from the committed
> JSON. The `MONIKA_FIG_TITLES=0` env var drops the embedded "Figura N" banner for
> paper-ready figures (default ON for development); the flag lives in `plot_style.py`
> and is wired into `eval_active_model.py` and notebooks 01–03.

Results for the active run `..._20260612_003247` (INT8, shipped config
`min_tokens=128, ema_alpha=0.40, no logit_bias`):

| Split | n | Accuracy | EN | ES |
|-------|---|----------|----|----|
| **test_final** (held-out) | 20 | **60.0%** | 60% | 60% |
| dev | 40 | 70.0% | 75% | 65% |
| pooled | 60 | 66.7% | 70% | 63% |

**Quantization cost (FP32 vs INT8, same locked config).** Both run on the eval set:

| Split | INT8 (prod) | FP32 (ref) | FP32−INT8 | pred. agreement |
|-------|-------------|------------|-----------|-----------------|
| test_final | 60.0% | 60.0% | **0.0 pp** | 90% |
| dev | 70.0% | 72.5% | +2.5 pp | 95% |
| pooled | 66.7% | 68.3% | +1.6 pp | 93% |

INT8 costs **nothing on the held-out set** and ≤1 scenario on dev (within noise),
so INT8 stays in production. **Inference latency (CPU, p50/p95, NB03 benchmark):**
INT8 1.7/2.5 ms @16 tok → 5.2/6.0 ms @128 tok; FP32 6.9/8.2 → 15.6/16.9 ms — INT8
is **~3.0–4.1× faster**. End-to-end detector (push→emit): INT8 p95 **3.1 ms**,
FP32 p95 9.6 ms — both far under the 80 ms real-time target.

Per-emotion (pooled, n=6 each): `admiration` & `neutral` 100%, `sadness`/`fear`
83%, `optimism` 67%, `joy`/`love`/`curiosity`/`anger` 50%, `disgust` 33%.
Dominant error sink is **sadness** (joy/love/anger leak into it on ES);
**disgust** is weakest (single GoEmotions source label). The dev sweep over
`min_tokens∈{64,128}`, `ema_alpha∈{0.30,0.40,0.50}` and neutral `logit_bias`
moved dev accuracy by ≤1 scenario/40 (noise) and the neutral bias gave no gain
(neutral recall already 100%, 0 false positives), so the shipped config was kept
unchanged — no overfitting to a 40-sample dev set.

**Label note**: `test_es_love_medium` (deceased grandmother) is a mixed
love/grief case; `expected=love` was kept after manual review because the
dominant frame is gratitude/affection. Documented in the results JSON `notes`.

## Key architecture rules (from project spec)

- Modules must have defined inputs/outputs before implementation starts.
- No hardcoded paths, IPs, or credentials — use config files or env vars.
- Notebooks go in `Modulo A/` for experimentation; production code goes in `src/` (not yet created).
- The system base (without optional CV modules) must always work.
- Module interface changes require updating the architecture docs first.
