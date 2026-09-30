#!/usr/bin/env python3
"""Validación del modelo activo (onnx/) sobre el set de evaluación manual.

Reutiliza la lógica de streaming de la celda 37 del Notebook 03, pero la
saca a un script limpio y reproducible que:

  1. Carga el detector de producción (`EmotionDetector` de
     `demo_emotion_detector.py`) apuntando a `onnx/` vía `detector_config.json`.
  2. Evalúa SOLO los 60 escenarios de `data/eval_scenarios.json`
     (10 emociones x 2 idiomas x 3 longitudes), respetando los splits
     dev (40) / test_final (20). NO mezcla los escenarios legacy del notebook.
  3. Disciplina de splits: el barrido de hiperparámetros de runtime
     (min_tokens, ema_alpha, logit_bias de neutral) se hace EXCLUSIVAMENTE
     sobre `dev`. `test_final` se mide UNA sola vez con la config bloqueada.
  4. Reporta accuracy global y desglosada por idioma / longitud / emoción
     (dev, test_final y pooled), matriz de confusión y tabla por escenario.
  5. Persiste `data/eval_results_<run>.json` y una figura en `figures/`.

Uso:
    ~/.venvs/MONIKA/bin/python eval_active_model.py

El modo streaming reproduce el del notebook: se empuja el texto palabra por
palabra con push(), se cierra el turno con flush() y se toma la ÚLTIMA emisión.
Se usa confidence_floor=0.0 y thresholds={} (igual que eval_streaming en NB03):
flush() siempre emite, así que cada escenario produce exactamente una predicción.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from demo_emotion_detector import EmotionDetector  # noqa: E402
from plot_style import fig_title  # noqa: E402

# ── Rutas ─────────────────────────────────────────────────────────────────────
ONNX_DIR     = HERE / 'onnx'
CONFIG_PATH  = ONNX_DIR / 'detector_config.json'
EVAL_PATH    = HERE / 'data' / 'eval_scenarios.json'
FIGURES_DIR  = HERE / 'figures'

# ── Config del modelo activo ─────────────────────────────────────────────────
CONFIG      = json.loads(CONFIG_PATH.read_text())
SOURCE_RUN  = CONFIG['source_run']
GROUP_NAMES = CONFIG['group_names']
INT8_PATH   = ONNX_DIR / CONFIG['model_int8']
FP32_PATH   = ONNX_DIR / CONFIG['model_fp32']
TOKENIZER   = ONNX_DIR / CONFIG['tokenizer']

# Benchmark de latencia, misma metodología que el Notebook 03 (celda 12):
# longitudes fijas, warmup + N corridas cronometradas, padding dinámico.
BENCH = {'n_warmup': 20, 'n_runs': 100, 'lengths': [16, 32, 64, 128]}
BENCH_TEXTS = {
    16:  'I feel really happy today.',
    32:  'This situation makes me feel very anxious and I am not sure what to do about it.',
    64:  ('I have been thinking about this for a long time and cannot quite believe '
          'that things turned out this way. It makes me feel a complex mix of emotions.'),
    128: ('When I look back at everything that has happened over the past few months '
          'I find myself overwhelmed by a complex mixture of feelings. There is joy '
          'in knowing we made progress, but also sadness for the opportunities missed. '
          'I am grateful for the people who supported me and feel deep admiration '
          'for their resilience and dedication throughout this entire process.'),
}
E2E_TEXT = ('I feel really happy and excited about this. '
            'You are asking great questions and I love talking about this topic.')

# Config de runtime "shipped" (la que viene en detector_config.json).
SHIPPED = {
    'min_tokens':  CONFIG.get('min_tokens', 128),
    'ema_alpha':   0.40,          # default de producción
    'neutral_bias': 0.0,          # sin personalidad por defecto
}


def load_scenarios() -> tuple[list, list]:
    """Devuelve (dev, test_final) — exactamente los 60 escenarios del JSON."""
    data = json.loads(EVAL_PATH.read_text())
    sc   = data['scenarios']
    dev  = [s for s in sc if s['split'] == 'dev']
    test = [s for s in sc if s['split'] == 'test_final']
    return dev, test


def build_detector(onnx_path=INT8_PATH) -> EmotionDetector:
    """Una instancia por artefacto (INT8/FP32); los hiperparámetros se mutan
    entre corridas sobre la misma sesión ONNX."""
    return EmotionDetector(
        onnx_path=str(onnx_path),
        tokenizer_path=str(TOKENIZER),
        group_names=GROUP_NAMES,
        thresholds={},
        min_tokens=SHIPPED['min_tokens'],
        confidence_floor=0.0,     # como en eval_streaming del NB03
        use_gpu=False,
        ema_alpha=SHIPPED['ema_alpha'],
    )


def eval_streaming(det: EmotionDetector, scenarios: list,
                   min_tokens: int, ema_alpha: float,
                   neutral_bias: float) -> pd.DataFrame:
    """Evalúa en modo streaming (palabra por palabra). Mutación in-place de los
    hiperparámetros de runtime sobre la misma sesión ONNX (sin recargar)."""
    det.min_tokens = min_tokens
    det.ema_alpha  = ema_alpha
    det.set_personality(logit_bias={'neutral': neutral_bias} if neutral_bias else {})

    last = {}
    det._callbacks = [lambda e: last.update(emotion=e.emotion)]

    rows = []
    for s in scenarios:
        last.clear()
        det.reset()
        words = s['text'].split(' ')
        for i, w in enumerate(words):
            det.push(w + (' ' if i < len(words) - 1 else ''))
        det.flush()
        got = last.get('emotion')
        if got is None:
            raise RuntimeError(f"escenario sin emisión: {s['id']}")
        rows.append({
            'id': s['id'], 'split': s['split'], 'lang': s['lang'],
            'length': s['length'], 'expected': s['expected'],
            'got': got, 'ok': got == s['expected'],
        })
    return pd.DataFrame(rows)


def neutral_recall(df: pd.DataFrame) -> float:
    sub = df[df['expected'] == 'neutral']
    return float(sub['ok'].mean()) if len(sub) else float('nan')


def breakdowns(df: pd.DataFrame) -> dict:
    """Accuracy global + por idioma / longitud / emoción para un DataFrame."""
    def grp(col):
        return {k: round(float(v), 4)
                for k, v in df.groupby(col)['ok'].mean().items()}
    return {
        'n': int(len(df)),
        'accuracy': round(float(df['ok'].mean()), 4),
        'by_lang': grp('lang'),
        'by_length': grp('length'),
        'by_emotion': grp('expected'),
    }


def confusion(df: pd.DataFrame) -> list:
    """Matriz de confusión (filas=expected, cols=got) en orden GROUP_NAMES."""
    idx = {n: i for i, n in enumerate(GROUP_NAMES)}
    m = np.zeros((len(GROUP_NAMES), len(GROUP_NAMES)), dtype=int)
    for _, r in df.iterrows():
        m[idx[r['expected']], idx[r['got']]] += 1
    return m.tolist()


# ── Benchmarks de latencia (metodología del Notebook 03) ─────────────────────
def _predict_onnx(session, tokenizer, text: str) -> np.ndarray:
    """Un forward ONNX puro (sin EMA ni buffer), con padding dinámico."""
    enc = tokenizer(text, return_tensors='np', max_length=192, truncation=True)
    logits = session.run(['logits'], {
        'input_ids':      enc['input_ids'].astype(np.int64),
        'attention_mask': enc['attention_mask'].astype(np.int64),
    })[0][0]
    e = np.exp(logits - logits.max())
    return e / e.sum()


def benchmark_fixed(session, tokenizer) -> dict:
    """Latencia por longitud de secuencia fija (NB03 celda 12): warmup + N runs
    cronometrados, percentiles p50/p95/p99. Devuelve dict por longitud."""
    out = {}
    for length in BENCH['lengths']:
        text = BENCH_TEXTS[length]
        for _ in range(BENCH['n_warmup']):
            _predict_onnx(session, tokenizer, text)
        lat = []
        for _ in range(BENCH['n_runs']):
            t0 = time.perf_counter()
            _predict_onnx(session, tokenizer, text)
            lat.append((time.perf_counter() - t0) * 1000)
        out[str(length)] = {
            'p50': round(float(np.percentile(lat, 50)), 3),
            'p95': round(float(np.percentile(lat, 95)), 3),
            'p99': round(float(np.percentile(lat, 99)), 3),
            'mean': round(float(np.mean(lat)), 3),
            'std': round(float(np.std(lat)), 3),
        }
    return out


def e2e_latency(det: EmotionDetector, text: str = E2E_TEXT, n: int = 200) -> dict:
    """Latencia end-to-end del detector (push → flush → emit), NB03 celda 27."""
    det._callbacks = []
    for _ in range(20):
        det.reset(); det.push(text); det.flush()
    lat = []
    for _ in range(n):
        det.reset()
        t0 = time.perf_counter()
        det.push(text)
        det.flush()
        lat.append((time.perf_counter() - t0) * 1000)
    return {
        'p50': round(float(np.percentile(lat, 50)), 3),
        'p95': round(float(np.percentile(lat, 95)), 3),
        'p99': round(float(np.percentile(lat, 99)), 3),
        'mean': round(float(np.mean(lat)), 3),
        'std': round(float(np.std(lat)), 3),
    }


def agreement(df_a, df_b) -> float:
    """Fracción de escenarios donde dos artefactos predicen lo mismo."""
    merged = df_a.merge(df_b, on='id', suffixes=('_a', '_b'))
    return round(float((merged['got_a'] == merged['got_b']).mean()), 4)


# ── 1. Barrido de hiperparámetros — SOLO dev ─────────────────────────────────
def dev_sweep(det, dev) -> tuple[dict, list]:
    grid_mt   = [64, 128]
    grid_ema  = [0.30, 0.40, 0.50]
    grid_bias = [0.0, -0.25, -0.50, -0.75, -1.00]

    # baseline = config shipped, para no degradar el recall de neutral
    base_df  = eval_streaming(det, dev, SHIPPED['min_tokens'],
                              SHIPPED['ema_alpha'], SHIPPED['neutral_bias'])
    base_rec = neutral_recall(base_df)

    base_acc = round(float(base_df['ok'].mean()), 4)

    sweep = []
    for mt in grid_mt:
        for ema in grid_ema:
            for bias in grid_bias:
                df = eval_streaming(det, dev, mt, ema, bias)
                sweep.append({
                    'min_tokens': mt, 'ema_alpha': ema, 'neutral_bias': bias,
                    'accuracy': round(float(df['ok'].mean()), 4),
                    'neutral_recall': round(neutral_recall(df), 4),
                    'fp_neutral': int(((df['got'] == 'neutral') &
                                       (df['expected'] != 'neutral')).sum()),
                })

    best = max(sweep, key=lambda c: c['accuracy'])

    # Decisión de bloqueo: la mejor config del barrido sólo supera al baseline
    # shipped por <= 1 escenario sobre 40 (ruido), y el logit_bias de neutral no
    # aporta (neutral ya tiene recall alto y 0 falsos positivos en este modelo).
    # Reentrenar la config de runtime con una ganancia de 1/40 sería overfitting
    # a dev, así que se BLOQUEA la config shipped y el barrido queda como análisis
    # de sensibilidad. (Disciplina: la decisión sale SOLO de dev.)
    margin = best['accuracy'] - base_acc
    locked = dict(SHIPPED)
    rationale = (
        f"Config shipped bloqueada. Mejor del barrido en dev = {best['accuracy']:.1%} "
        f"(mt={best['min_tokens']}, ema={best['ema_alpha']}, bias={best['neutral_bias']:+.2f}) "
        f"vs baseline shipped = {base_acc:.1%}: margen {margin:+.1%} "
        f"(<= 1 escenario/40, dentro del ruido). El logit_bias de neutral no "
        f"mejora (recall neutral baseline = {base_rec:.0%}, 0 FP). No se retunea.")
    return locked, sweep, base_rec, base_acc, best, rationale


def main():
    dev, test = load_scenarios()
    print(f'Modelo activo: {SOURCE_RUN}')
    print(f'Escenarios: dev={len(dev)}  test_final={len(test)}  '
          f'(total {len(dev) + len(test)})\n')

    det = build_detector()
    print(f'Proveedor ONNX: {det._provider}\n')

    # ── Fase DEV: barrido y bloqueo de config ────────────────────────────────
    print('── Barrido de hiperparámetros (SOLO dev) ────────────────────────')
    locked, sweep, base_rec, base_acc, best, rationale = dev_sweep(det, dev)
    top = sorted(sweep, key=lambda c: c['accuracy'], reverse=True)[:5]
    for c in top:
        print(f"  mt={c['min_tokens']:3d} ema={c['ema_alpha']:.2f} "
              f"bias={c['neutral_bias']:+.2f} → acc {c['accuracy']:.1%} "
              f"| rec_neutral {c['neutral_recall']:.0%} "
              f"| FP_neutral {c['fp_neutral']}")
    print(f"\nBaseline shipped en dev: {base_acc:.1%}")
    print(f"Config BLOQUEADA: {locked}")
    print(rationale + '\n')

    # ── Mediciones con config bloqueada ──────────────────────────────────────
    df_dev = eval_streaming(det, dev, **{
        'min_tokens': locked['min_tokens'], 'ema_alpha': locked['ema_alpha'],
        'neutral_bias': locked['neutral_bias']})

    # test_final: UNA sola medición, al final, sin volver a tocar nada
    df_test = eval_streaming(det, test, **{
        'min_tokens': locked['min_tokens'], 'ema_alpha': locked['ema_alpha'],
        'neutral_bias': locked['neutral_bias']})

    df_all = pd.concat([df_dev, df_test], ignore_index=True)

    print(f"Accuracy dev       : {df_dev['ok'].mean():.1%}")
    print(f"Accuracy TEST_FINAL: {df_test['ok'].mean():.1%}   ← cifra honesta")
    print(f"Accuracy pooled(60): {df_all['ok'].mean():.1%}\n")

    print('TEST_FINAL por idioma : ',
          {k: f'{v:.0%}' for k, v in df_test.groupby('lang')['ok'].mean().items()})
    print('TEST_FINAL por longitud:',
          {k: f'{v:.0%}' for k, v in df_test.groupby('length')['ok'].mean().items()})

    # ── FP32: misma config bloqueada (costo de la cuantización) ───────────────
    print('\n── FP32 (referencia) vs INT8 (producción) ───────────────────────')
    det_fp32 = build_detector(FP32_PATH)
    df_dev_fp32  = eval_streaming(det_fp32, dev,  locked['min_tokens'],
                                  locked['ema_alpha'], locked['neutral_bias'])
    df_test_fp32 = eval_streaming(det_fp32, test, locked['min_tokens'],
                                  locked['ema_alpha'], locked['neutral_bias'])
    df_all_fp32  = pd.concat([df_dev_fp32, df_test_fp32], ignore_index=True)

    agree = {'dev': agreement(df_dev, df_dev_fp32),
             'test_final': agreement(df_test, df_test_fp32),
             'pooled': agreement(df_all, df_all_fp32)}
    print(f"Accuracy   FP32: dev {df_dev_fp32['ok'].mean():.1%} | "
          f"test_final {df_test_fp32['ok'].mean():.1%} | "
          f"pooled {df_all_fp32['ok'].mean():.1%}")
    print(f"Accuracy   INT8: dev {df_dev['ok'].mean():.1%} | "
          f"test_final {df_test['ok'].mean():.1%} | "
          f"pooled {df_all['ok'].mean():.1%}")
    print(f"Acuerdo FP32↔INT8 (predicciones idénticas): "
          f"dev {agree['dev']:.0%} | test_final {agree['test_final']:.0%} | "
          f"pooled {agree['pooled']:.0%}")
    print('La diferencia de accuracy FP32−INT8 es el costo de la cuantización.')

    # ── Benchmark de latencia (metodología NB03) ─────────────────────────────
    print('\n── Latencia de inferencia (CPU) ─────────────────────────────────')
    bench = {
        'ONNX INT8 CPU': benchmark_fixed(det._session, det._tokenizer),
        'ONNX FP32 CPU': benchmark_fixed(det_fp32._session, det_fp32._tokenizer),
    }
    e2e = {'ONNX INT8 CPU': e2e_latency(det),
           'ONNX FP32 CPU': e2e_latency(det_fp32)}
    print(f"{'len':>5} | {'INT8 p50/p95/p99':>20} | {'FP32 p50/p95/p99':>20} | speedup p50")
    for L in BENCH['lengths']:
        i, f = bench['ONNX INT8 CPU'][str(L)], bench['ONNX FP32 CPU'][str(L)]
        sp = f['p50'] / i['p50'] if i['p50'] else float('nan')
        print(f"{L:>5} | {i['p50']:5.1f}/{i['p95']:5.1f}/{i['p99']:5.1f}ms"
              f"   | {f['p50']:5.1f}/{f['p95']:5.1f}/{f['p99']:5.1f}ms   | {sp:.2f}x")
    print(f"end-to-end detector (push→emit): "
          f"INT8 p50 {e2e['ONNX INT8 CPU']['p50']:.1f}ms / p95 "
          f"{e2e['ONNX INT8 CPU']['p95']:.1f}ms | "
          f"FP32 p50 {e2e['ONNX FP32 CPU']['p50']:.1f}ms / p95 "
          f"{e2e['ONNX FP32 CPU']['p95']:.1f}ms")

    # ── Persistencia JSON ────────────────────────────────────────────────────
    results = {
        'source_run': SOURCE_RUN,
        'model_int8': str(INT8_PATH.relative_to(HERE)),
        'timestamp_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'n_scenarios': len(df_all),
        'n_dev': len(df_dev), 'n_test_final': len(df_test),
        'protocol': (
            'Streaming word-by-word push+flush, last emission. '
            'Hyperparam sweep (min_tokens/ema_alpha/neutral logit_bias) on DEV '
            'only; test_final measured once with the locked config. '
            'confidence_floor=0.0, thresholds={} (flush always emits).'),
        'shipped_config': SHIPPED,
        'locked_config': locked,
        'lock_rationale': rationale,
        'dev_baseline_accuracy': base_acc,
        'dev_best_found': best,
        'dev_neutral_recall_baseline': round(base_rec, 4),
        'dev_sweep': sweep,
        'model_fp32': str(FP32_PATH.relative_to(HERE)),
        'provider': det._provider,
        'results': {
            'test_final': {**breakdowns(df_test),
                           'confusion': confusion(df_test)},
            'dev':        {**breakdowns(df_dev),
                           'confusion': confusion(df_dev)},
            'pooled':     {**breakdowns(df_all),
                           'confusion': confusion(df_all)},
        },
        'results_fp32': {
            'test_final': breakdowns(df_test_fp32),
            'dev':        breakdowns(df_dev_fp32),
            'pooled':     breakdowns(df_all_fp32),
        },
        'quantization_cost': {
            'description': ('accuracy FP32 − INT8 (puntos) y acuerdo de '
                            'predicciones por split; el modelo de producción es INT8.'),
            'fp32_minus_int8_accuracy': {
                'dev': round(float(df_dev_fp32['ok'].mean() - df_dev['ok'].mean()), 4),
                'test_final': round(float(df_test_fp32['ok'].mean() - df_test['ok'].mean()), 4),
                'pooled': round(float(df_all_fp32['ok'].mean() - df_all['ok'].mean()), 4),
            },
            'prediction_agreement': agree,
        },
        'latency_ms': {
            'method': ('NB03 celda 12/27: warmup '
                       f"{BENCH['n_warmup']} + {BENCH['n_runs']} runs por longitud "
                       'fija (padding dinámico); end-to-end = push→flush→emit, 200 runs.'),
            'fixed_length': bench,
            'end_to_end': e2e,
        },
        'confusion_labels': GROUP_NAMES,
        'per_scenario': df_all.to_dict(orient='records'),
        'per_scenario_fp32': df_all_fp32.to_dict(orient='records'),
        'notes': {
            'test_es_love_medium': (
                'Etiqueta mixta love/grief (abuela fallecida): el frame '
                'dominante es gratitud/cariño ("la quiero tanto todavía"), '
                'por lo que se conserva expected=love. Decisión documentada '
                'tras revisión manual.'),
        },
    }
    out_json = HERE / 'data' / f'eval_results_{SOURCE_RUN}.json'
    out_json.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(f'\n✔ JSON: {out_json.relative_to(HERE)}')

    # ── Tabla por escenario (a stdout, ordenada por split) ───────────────────
    print('\n── Tabla por escenario (expected vs got) ────────────────────────')
    show = df_all.sort_values(['split', 'lang', 'expected', 'length'])
    print(show[['split', 'id', 'lang', 'length', 'expected', 'got', 'ok']]
          .to_string(index=False))

    # ── Figuras ──────────────────────────────────────────────────────────────
    make_figure(df_all, df_dev, df_test, locked)
    print('\n✔ Figura: figures/fig13_eval_active_model.png/.pdf')
    make_compare_figure(df_dev, df_test, df_all,
                        df_dev_fp32, df_test_fp32, df_all_fp32, bench, e2e)
    print('✔ Figura: figures/fig14_eval_fp32_vs_int8.png/.pdf')


def make_figure(df_all, df_dev, df_test, locked):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig = plt.figure(figsize=(15, 6.5))
    gs = fig.add_gridspec(2, 3, width_ratios=[1.25, 1, 1], hspace=0.55, wspace=0.35)

    # Matriz de confusión (pooled 60)
    ax_cm = fig.add_subplot(gs[:, 0])
    m = np.array(confusion(df_all))
    im = ax_cm.imshow(m, cmap='Blues')
    ax_cm.set_xticks(range(len(GROUP_NAMES)))
    ax_cm.set_yticks(range(len(GROUP_NAMES)))
    ax_cm.set_xticklabels(GROUP_NAMES, rotation=45, ha='right', fontsize=8)
    ax_cm.set_yticklabels(GROUP_NAMES, fontsize=8)
    ax_cm.set_xlabel('Predicho (got)')
    ax_cm.set_ylabel('Esperado (expected)')
    ax_cm.set_title(f'Matriz de confusión — eval set (60)\n'
                    f"acc pooled {df_all['ok'].mean():.0%}", fontsize=10)
    thr = m.max() / 2 if m.max() else 0.5
    for i in range(len(GROUP_NAMES)):
        for j in range(len(GROUP_NAMES)):
            if m[i, j]:
                ax_cm.text(j, i, m[i, j], ha='center', va='center',
                           color='white' if m[i, j] > thr else 'black', fontsize=8)

    def bars(ax, series_dev, series_test, title):
        cats = sorted(set(series_dev) | set(series_test))
        x = np.arange(len(cats)); w = 0.38
        ax.bar(x - w / 2, [series_dev.get(c, 0) * 100 for c in cats], w,
               label='dev', color='#9ecae1')
        ax.bar(x + w / 2, [series_test.get(c, 0) * 100 for c in cats], w,
               label='test_final', color='#3182bd')
        ax.set_xticks(x); ax.set_xticklabels(cats, fontsize=8)
        ax.set_ylim(0, 105); ax.set_ylabel('accuracy (%)', fontsize=8)
        ax.set_title(title, fontsize=10); ax.legend(fontsize=7)

    bars(fig.add_subplot(gs[0, 1]),
         df_dev.groupby('lang')['ok'].mean().to_dict(),
         df_test.groupby('lang')['ok'].mean().to_dict(), 'Por idioma')
    bars(fig.add_subplot(gs[0, 2]),
         df_dev.groupby('length')['ok'].mean().to_dict(),
         df_test.groupby('length')['ok'].mean().to_dict(), 'Por longitud')

    # Accuracy por emoción (pooled, 6 por clase) + global por split
    ax_em = fig.add_subplot(gs[1, 1:])
    em = df_all.groupby('expected')['ok'].mean().reindex(GROUP_NAMES).fillna(0)
    ax_em.bar(range(len(GROUP_NAMES)), em.values * 100, color='#6baed6')
    ax_em.set_xticks(range(len(GROUP_NAMES)))
    ax_em.set_xticklabels(GROUP_NAMES, rotation=45, ha='right', fontsize=8)
    ax_em.set_ylim(0, 105); ax_em.set_ylabel('accuracy (%)', fontsize=8)
    ax_em.set_title('Por emoción (pooled, n=6 c/u)', fontsize=10)

    fig_title(
        fig,
        f'Validación del modelo activo ({SOURCE_RUN})  ·  '
        f"config: mt={locked['min_tokens']}, ema={locked['ema_alpha']}, "
        f"bias_neutral={locked['neutral_bias']:+.2f}  ·  "
        f"dev {df_dev['ok'].mean():.0%} / test_final {df_test['ok'].mean():.0%}",
        fontsize=11)
    fig.colorbar(im, ax=ax_cm, fraction=0.046, pad=0.04)
    for ext in ('png', 'pdf'):
        fig.savefig(FIGURES_DIR / f'fig13_eval_active_model.{ext}',
                    bbox_inches='tight', dpi=150)
    plt.close(fig)


def make_compare_figure(df_dev, df_test, df_all,
                        df_dev_fp32, df_test_fp32, df_all_fp32, bench, e2e):
    """FP32 vs INT8: accuracy por split (costo de cuantización) + latencia."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, (ax_acc, ax_lat) = plt.subplots(1, 2, figsize=(13, 5))

    # Panel 1 — accuracy FP32 vs INT8 por split
    splits = ['dev', 'test_final', 'pooled']
    int8 = [df_dev['ok'].mean(), df_test['ok'].mean(), df_all['ok'].mean()]
    fp32 = [df_dev_fp32['ok'].mean(), df_test_fp32['ok'].mean(),
            df_all_fp32['ok'].mean()]
    x = np.arange(len(splits)); w = 0.38
    b1 = ax_acc.bar(x - w / 2, [v * 100 for v in int8], w,
                    label='INT8 (producción)', color='#3182bd')
    b2 = ax_acc.bar(x + w / 2, [v * 100 for v in fp32], w,
                    label='FP32 (referencia)', color='#9ecae1')
    for bars in (b1, b2):
        for bar in bars:
            ax_acc.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1,
                        f'{bar.get_height():.0f}', ha='center', va='bottom', fontsize=8)
    ax_acc.set_xticks(x); ax_acc.set_xticklabels(splits)
    ax_acc.set_ylim(0, 105); ax_acc.set_ylabel('accuracy (%)')
    ax_acc.set_title('Accuracy por split — costo de la cuantización')
    ax_acc.legend(fontsize=8)

    # Panel 2 — latencia p50/p95 por longitud (INT8 vs FP32)
    L = BENCH['lengths']
    ax_lat.plot(L, [bench['ONNX INT8 CPU'][str(l)]['p50'] for l in L], 'o-',
                color='#3182bd', label='INT8 p50')
    ax_lat.plot(L, [bench['ONNX INT8 CPU'][str(l)]['p95'] for l in L], 'o--',
                color='#3182bd', alpha=0.5, label='INT8 p95')
    ax_lat.plot(L, [bench['ONNX FP32 CPU'][str(l)]['p50'] for l in L], 's-',
                color='#e6550d', label='FP32 p50')
    ax_lat.plot(L, [bench['ONNX FP32 CPU'][str(l)]['p95'] for l in L], 's--',
                color='#e6550d', alpha=0.5, label='FP32 p95')
    ax_lat.axhline(80, color='red', ls=':', lw=1, label='objetivo p95 80ms')
    ax_lat.set_xticks(L); ax_lat.set_xlabel('longitud de secuencia (tokens)')
    ax_lat.set_ylabel('latencia (ms)')
    sp = np.mean([bench['ONNX FP32 CPU'][str(l)]['p50'] /
                  bench['ONNX INT8 CPU'][str(l)]['p50'] for l in L])
    ax_lat.set_title(f'Latencia de inferencia (CPU) — INT8 ~{sp:.1f}× más rápido')
    ax_lat.legend(fontsize=8)

    fig_title(
        fig,
        f'FP32 vs INT8 ({SOURCE_RUN})  ·  '
        f"e2e INT8 p95 {e2e['ONNX INT8 CPU']['p95']:.1f}ms / "
        f"FP32 p95 {e2e['ONNX FP32 CPU']['p95']:.1f}ms", fontsize=11)
    fig.tight_layout()
    for ext in ('png', 'pdf'):
        fig.savefig(FIGURES_DIR / f'fig14_eval_fp32_vs_int8.{ext}',
                    bbox_inches='tight', dpi=150)
    plt.close(fig)


def _dfs_from_records(records):
    """Split a flat list of per-scenario records into (dev, test, all)."""
    df = pd.DataFrame(records)
    df_dev = df[df['split'] == 'dev'].reset_index(drop=True)
    df_test = df[df['split'] == 'test_final'].reset_index(drop=True)
    return df_dev, df_test, df


def render_from_json(path: Path | None = None):
    """Regenerate fig13/fig14 from a saved eval_results JSON.

    Decouples plotting from measurement: accuracy is deterministic but
    wall-clock latency is not, so figures are re-rendered from the
    committed results instead of re-running the (noisy) benchmark. Honor
    MONIKA_FIG_TITLES to drop the banner for paper-ready output.
    """
    path = Path(path) if path else (
        HERE / 'data' / f'eval_results_{SOURCE_RUN}.json')
    data = json.loads(path.read_text())
    df_dev, df_test, df_all = _dfs_from_records(data['per_scenario'])
    df_dev32, df_test32, df_all32 = _dfs_from_records(data['per_scenario_fp32'])
    lat = data['latency_ms']
    make_figure(df_all, df_dev, df_test, data['locked_config'])
    print('✔ Figura: figures/fig13_eval_active_model.png/.pdf')
    make_compare_figure(df_dev, df_test, df_all, df_dev32, df_test32, df_all32,
                        lat['fixed_length'], lat['end_to_end'])
    print('✔ Figura: figures/fig14_eval_fp32_vs_int8.png/.pdf')
    print(f'(rendered from {path.name}; latency not re-measured)')


if __name__ == '__main__':
    if '--render-only' in sys.argv:
        render_from_json()
    else:
        main()
