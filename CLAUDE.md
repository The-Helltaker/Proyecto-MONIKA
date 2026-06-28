# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

**MONIKA** is a holographic avatar assistant that runs 100% locally. The repo currently contains **Módulo A** — real-time text emotion detection — the primary module for the class project. Future modules (B: lip sync, C: voice emotion) are designed but not yet implemented.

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

## Architecture: Módulo A

The module exposes a **streaming push/flush interface**:

```python
detector.push(chunk: str)   # non-blocking; accumulates text
detector.flush()            # signals end of LLM turn; forces inference
detector.on_emotion(cb)     # register callback for EmotionEvent
```

`EmotionEvent` carries `{"emotion": str, "confidence": float, "timestamp_ms": float}` and is broadcast to two consumers: the **Avatar Controller** (facial expression) and the **TTS Engine** (tone of voice before synthesis starts).

Inference is triggered when the buffer reaches `min_tokens` (default 64 from demo, 128 from `detector_config.json`) near a sentence boundary, or `2 × min_tokens` regardless. A **probability EMA** (`ema_alpha = 0.40`) smooths successive predictions within a turn. A **`confidence_floor`** (0.65) suppresses low-confidence mid-turn emissions; `flush()` always emits regardless of confidence.

**Personality system**: `set_personality(thresholds, logit_bias)` adjusts logits before softmax per-class without retraining. This handles distribution shift from Reddit-trained GoEmotions to assistant-generated text with eccentric personalities. `disgust` has a fixed threshold of 0.68 set in the Output Formatter (not in the model).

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

| Sequence length | p50 | p95 |
|-----------------|-----|-----|
| 16 tokens | ~35 ms | ~52 ms |
| 128 tokens | ~38 ms | ~59 ms |

FP32 is ~2.6× slower than INT8 on CPU. GPU via `CUDAExecutionProvider` is used automatically when available.

## Key architecture rules (from project spec)

- Modules must have defined inputs/outputs before implementation starts.
- No hardcoded paths, IPs, or credentials — use config files or env vars.
- Notebooks go in `Modulo A/` for experimentation; production code goes in `src/` (not yet created).
- The system base (without optional CV modules) must always work.
- Module interface changes require updating the architecture docs first.
