# Paper handoff — Módulo A (MONIKA)

**Purpose.** Everything a fresh Claude Code session needs to turn `main.tex` (existing
IEEEtran draft) into a correct, defensible paper. The draft was written against the
**old XLM-RoBERTa pipeline** and contains numbers that no longer match the shipped,
validated model. This file is the single source of truth for the corrected numbers.

> ⚠️ **Most important fact:** the shipped/validated model is
> **`distilbert-base-multilingual-cased`** (run `..._20260612_003247`), **not**
> XLM-RoBERTa. The draft's abstract, §3.2 "Model Architecture", Table II
> (hyperparameters), Table III (per-class), Table V (latency = "76 ms P95"), and §4.3
> (20-scenario eval) are all stale and must be rewritten from the numbers below.

---

## 1. Source-of-truth files (read these, do not trust the draft)

| What | Path |
|---|---|
| Manual eval results (INT8 + FP32 + latency + per-scenario) | `data/eval_results_distilbert-base-multilingual-cased_full_20260612_003247.json` |
| GoEmotions test metrics (active run) | `models/distilbert-base-multilingual-cased_full_20260612_003247/classification_report.txt`, `.../test_results.json` |
| Training config (active run) | `test_results.json` → `config` block |
| Active ONNX config | `onnx/detector_config.json` |
| Production detector code | `demo_emotion_detector.py` (`EmotionDetector` class) |
| Eval driver (reproduces everything) | `eval_active_model.py` (`~/.venvs/MONIKA/bin/python eval_active_model.py`) |
| Class collapse schema | `data/collapse_schema.json` |
| Project context / numbers narrative | `context.md`, `../CLAUDE.md` (both already updated to the active model) |

---

## 2. Corrected facts (use verbatim)

### Model
- **Shipped model:** `distilbert-base-multilingual-cased`, 6-layer DistilBERT, multilingual EN+ES.
- Run name (cite as `source_run`): `distilbert-base-multilingual-cased_full_20260612_003247`.
- An XLM-RoBERTa-base variant **was also trained** (`xlm-roberta-base_full_20260503_110020`)
  but is **not** the shipped model. If §3.2 wants to justify the choice, the honest framing is:
  *DistilBERT-multilingual was shipped because it delivers comparable macro-F1 to XLM-RoBERTa
  at a fraction of the latency/footprint, which matters for the sub-80 ms on-device target.*
  Do **not** keep the current §3.2 text that argues *against* DistilBERT and *for* XLM-RoBERTa — it is now inverted.

### Training hyperparameters (replace Table II)
From `test_results.json` → `config`:
- Base model: `distilbert-base-multilingual-cased`
- max_length: 128
- batch size: 32
- epochs: 4 (early-stopped; best epoch = 4, monitoring F1-macro, patience 3)
- learning rate: 2e-5
- warmup ratio: 0.1
- weight decay: 0.05
- gradient clipping: 1.0
- SEED: 42
- Class imbalance: `compute_class_weight='balanced'` as CE sample weights (unchanged from draft).

### GoEmotions combined (EN+ES) test set — per-class (replace Table III)
Source: `classification_report.txt` (n = 10,824). **macro-F1 = 0.544**, accuracy = 0.55, weighted-F1 = 0.55.

| Class | P | R | F1 | support |
|---|---|---|---|---|
| joy | 0.63 | 0.72 | 0.67 | 951 |
| love | 0.75 | 0.73 | 0.74 | 1228 |
| admiration | 0.53 | 0.56 | 0.55 | 1295 |
| optimism | 0.45 | 0.61 | 0.52 | 539 |
| curiosity | 0.51 | 0.65 | 0.57 | 1212 |
| sadness | 0.45 | 0.57 | 0.50 | 650 |
| anger | 0.44 | 0.53 | 0.48 | 1238 |
| disgust | 0.36 | 0.54 | 0.43 | 246 |
| fear | 0.42 | 0.61 | 0.50 | 264 |
| neutral | 0.68 | 0.38 | 0.49 | 3201 |
| **macro avg** | **0.52** | **0.59** | **0.54** | 10824 |
| weighted avg | 0.58 | 0.55 | 0.55 | 10824 |

(The draft's Table III values — e.g. macro 0.56 — are from a different run. Use the table above.)

### Manual streaming eval (rewrite §4.3) — the headline result
Protocol: **60 scenarios = 10 emotions × 2 languages × 3 lengths**, split **dev (40) / test_final (20)**.
Evaluated end-to-end through the production `EmotionDetector` (push word-by-word → `flush()`),
INT8, **shipped config locked = `min_tokens=128, ema_alpha=0.40, no logit_bias`**.
Split discipline: hyperparameter sweep on **dev only**; **test_final measured once** with the locked config.

| Split | n | Accuracy | EN | ES |
|---|---|---|---|---|
| **test_final** (held-out, headline) | 20 | **60.0%** | 60% | 60% |
| dev | 40 | 70.0% | 75% | 65% |
| pooled | 60 | 66.7% | 70% | 63% |

Per-emotion (pooled, n=6 each): admiration 100%, neutral 100%, sadness 83%, fear 83%,
optimism 67%, joy 50%, love 50%, curiosity 50%, anger 50%, **disgust 33%** (weakest).
By length (test_final): short 62.5%, medium 33.3%, long 83.3%.
Dominant error sink = **sadness** (joy/love/anger leak into it, mostly ES); disgust weakest
(single GoEmotions source label).

**Statistical caveat to state explicitly:** n=20 is small. Wilson 95% CI for test_final 60%
is ≈ **[39%, 78%]**; for pooled 66.7% (n=60) ≈ **[54%, 77%]**. Present test_final as held-out
*confirmation*, and lean on pooled (n=60) + the GoEmotions macro-F1 (0.544, n=10,824) for the
precise quality claims. Do not over-claim from 20 samples.

**Label note (keep):** `test_es_love_medium` (deceased grandmother) is a mixed love/grief case;
`expected=love` kept after manual review (dominant frame = gratitude/affection). Documented in
the results JSON `notes`.

### Quantization cost (INT8 vs FP32) — new result, add to §4
Both configs run on the same eval set with the same locked config.

| Split | INT8 (prod) | FP32 (ref) | FP32 − INT8 | pred. agreement |
|---|---|---|---|---|
| test_final | 60.0% | 60.0% | **0.0 pp** | 90% |
| dev | 70.0% | 72.5% | +2.5 pp | 95% |
| pooled | 66.7% | 68.3% | +1.6 pp | 93% |

Conclusion: INT8 costs **nothing on the held-out set** (≤1 scenario elsewhere = noise), so INT8 ships.

### Latency (REPLACE Table V and the "76 ms P95" claims everywhere)
NB03 methodology (warmup 20 + 100 runs per fixed length, dynamic padding), CPUExecutionProvider.
**The old "76 ms P95 / 119 ms" numbers are wrong — delete them.**

INT8 fixed-length (ms):

| Tokens | p50 | p95 | p99 |
|---|---|---|---|
| 16 | 1.7 | 2.5 | 5.5 |
| 32 | 2.4 | 3.0 | 3.4 |
| 64 | 2.9 | 3.2 | 3.3 |
| 128 | 5.2 | 6.0 | 6.3 |

FP32 fixed-length (ms): 16 → 6.9/8.2/9.4; 32 → 7.8/8.8/9.2; 64 → 9.2/10.2/11.0; 128 → 15.6/16.9/17.2.

End-to-end detector (push→flush→emit, 200 runs): **INT8 p95 = 3.1 ms**, FP32 p95 = 9.6 ms.

Headline: INT8 is **~3.0–4.1× faster** than FP32 on CPU; **all configurations are far under the
80 ms target** (the sub-80 ms claim still holds, but with enormous margin — ~6 ms, not 76 ms).
GPU via `CUDAExecutionProvider` is used automatically when available; this machine ran CPU-only.

### Streaming architecture corrections (§3.5)
- `min_tokens` shipped default = **128** (not 64). Inference fires at `min_tokens` near a sentence
  boundary, or `2 × min_tokens` regardless.
- EMA α = 0.40 (unchanged). `confidence_floor` = 0.65 in production; `flush()` always emits regardless.
- `set_personality(thresholds, logit_bias)` adjusts logits pre-softmax without retraining (unchanged).
- Disgust 0.68 threshold: **resolved (2026-09-30)**. The 0.68 is not applied anywhere in
  production: `detector_config.json`, the demo and the eval all use `thresholds={}`. It belonged to the
  English-only baseline. The old `CLAUDE.md` claim was wrong and has been corrected, and the paper now says so.
- **Reframe (2026-09-30):** Módulo A now classifies the *user's* text; the assistant's emotion comes
  from inline LLM tags (README §4.1/§4.5). main.tex has been reframed accordingly; numbers unchanged.

---

## 3. Figure inventory (all in `figures/`, PNG + PDF)

| Fig | Use in paper |
|---|---|
| fig01 class_distribution | §3.1 dataset (raw 28-class imbalance) |
| fig04 cooccurrence_heatmap | §3.1 co-occurrence analysis (motivates collapse) |
| fig05 collapsed_distribution | §3.1 10-class result |
| fig06 training_curves_full | §3.3 training (active run) |
| fig07 f1_per_class_full | §4.1 per-class F1 (active run) |
| fig08 confusion_matrix_full | §4.1 confusion on GoEmotions test |
| fig09 latency_benchmark / fig10 speedup | §4.2 latency (regenerated, NB03) |
| **fig13 eval_active_model** | §4.3 manual eval (confusion + breakdowns) — **active model** |
| **fig14 eval_fp32_vs_int8** | §4 quantization cost + latency — **active model** |

Prefer **fig13/fig14** for the manual-eval and quantization story; they match the JSON numbers above.

---

## 4. Open items the next session must handle

1. **Create `references.bib`** — it does not exist yet. The draft `\cite{...}` keys are:
   mehrabian1971, mohammad2013, alm2005, devlin2019bert, demszky2020goemotions, conneau2020xlmr,
   plaza2012multilingual, cassell2000, pelachaud2009, huggingface_es, optimum, vatakis2007.
   Build a valid IEEEtran `.bib` for these (verify each entry; don't fabricate DOIs).
2. **Decide the XLM-RoBERTa framing** in §3.2 (see §2 above). Either flip to justify DistilBERT-multilingual,
   or add a short model-comparison subsection (both runs exist in `models/`). Recommended: brief honest comparison.
3. **Abstract** — rewrite numbers: model = DistilBERT-multilingual; macro-F1 = 0.544; manual eval =
   60-scenario protocol, test_final 60.0% / pooled 66.7%; latency = INT8 p95 6 ms @128 tok / e2e 3.1 ms
   (well under 80 ms). Remove "76 ms".
4. **Add the quantization-cost result** (new §4 subsection or paragraph) — it's a genuine contribution.
5. **Add the n=20 statistical caveat** (Wilson CIs) so the eval claims are defensible.
6. **Verify the build:** `pdflatex main.tex && bibtex main && pdflatex main.tex && pdflatex main.tex`
   from `Modulo A/`. Resolve all undefined references/citations before declaring done.
7. **Keep contributions list honest** — the streaming push/flush + EMA + ONNX-INT8 quantization-cost
   analysis + bilingual eval are the real contributions.

---

## 5. Reproduce everything in one command

```bash
cd "Modulo A"
~/.venvs/MONIKA/bin/python eval_active_model.py
```
Regenerates `data/eval_results_<run>.json`, `figures/fig13*`, `figures/fig14*`. Numbers are
deterministic (INT8 on CPU). If any number above disagrees with a fresh run, **trust the fresh run**
and update this file.
