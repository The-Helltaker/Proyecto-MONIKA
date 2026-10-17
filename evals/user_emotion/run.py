"""Emoción del usuario: Módulo A contra el LLM local, en el set manual del Módulo A.

Pregunta: ¿el LLM percibe la emoción del usuario igual o mejor que el Módulo A? Sí: el Módulo A
salió del flujo (2026-10-16). El tag <user:…> que usa llm_tag se probó en producción y se quitó el
2026-10-17 porque ningún módulo lo consume (README §4.5); aquí queda solo como forma de medir.

Variantes, sobre los 60 escenarios de `Modulo A/data/eval_scenarios.json` (dev 40 / test_final 20):
  modulo_a   EmotionDetector.classify() con la config de producción (ONNX INT8, CPU).
  llm_cls    El LLM como clasificador: prompt dedicado, temperatura 0. Cota superior del LLM.
  llm_tag    El prompt de producción (build_system_prompt) más la regla USER_TAG_RULE: el LLM empieza
             su respuesta normal con <user:clase>. Temperatura de config/llm.json, --runs repeticiones.
             Mide también si los tags del asistente siguen siendo válidos.
Las 10 clases se describen con sus etiquetas de origen de GoEmotions (collapse_schema.json), las
mismas con las que se entrenó el Módulo A. El prompt no se ajustó contra test_final.

Uso (desde la raíz del repo):
    ~/.venvs/MONIKA/bin/python evals/user_emotion/run.py --model-path <x.gguf> [--mmproj <mm.gguf>] [--runs 3]
"""
import argparse
import json
import os
import re
import statistics
import sys
import time
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('TRANSFORMERS_VERBOSITY', 'error')
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'Modulo A'))

from monika.emotion import EmotionEvent, EmotionTagParser, Repertoire  # noqa: E402
from monika.llm import LLMConfig, LocalLLM, build_system_prompt, format_user_message  # noqa: E402

HERE = Path(__file__).resolve().parent
MOD_A = ROOT / 'Modulo A'
USER_TAG_RE = re.compile(r'^\s*<user:([A-Za-z]+)>')
WORD_RE = re.compile(r'[a-z]+')


def class_lines(schema: dict) -> str:
    return '\n'.join(f'- {g}: {", ".join(schema["collapse_schema"][g])}' for g in schema['group_names'])


def user_tag_rule(schema: dict) -> str:
    """Regla medida el 2026-10-16 (mismo texto que estuvo en producción hasta el 2026-10-17)."""
    return ('\n\nAntes de tu respuesta, escribe <user:clase> con la emoción principal que percibes en el '
            'usuario, usando una de estas clases:\n' + class_lines(schema)
            + '\nDespués sigue con tu respuesta normal, empezando con tu propio tag.'
            ' Ejemplo: <user:sadness> <love:0.8> Lo siento mucho, aquí estoy contigo.')


def cls_prompt(schema: dict) -> str:
    return ('Clasifica la emoción principal que expresa el usuario en su mensaje. '
            'Responde solo con el nombre de una de estas clases, en minúsculas y sin nada más:\n'
            + class_lines(schema))


def timed_stream(llm, messages):
    t0, ttft, out = time.perf_counter(), None, []
    for piece in llm.stream(messages):
        ttft = ttft if ttft is not None else (time.perf_counter() - t0) * 1000
        out.append(piece)
    return ''.join(out), ttft, (time.perf_counter() - t0) * 1000


def parse_label(text: str, names) -> str:
    words = WORD_RE.findall(text.lower())
    return next((w for w in words if w in names), 'invalid')


def accuracy(rows, key='pred'):
    return round(sum(r[key] == r['expected'] for r in rows) / len(rows), 4) if rows else None


def breakdown(rows):
    out = {'n': len(rows), 'accuracy': accuracy(rows)}
    for field in ('lang', 'length', 'expected'):
        groups = {}
        for r in rows:
            groups.setdefault(r[field], []).append(r)
        out[f'by_{"emotion" if field == "expected" else field}'] = {k: accuracy(v) for k, v in sorted(groups.items())}
    return out


def by_split(rows):
    return {split: breakdown([r for r in rows if r['split'] == split] if split != 'pooled' else rows)
            for split in ('test_final', 'dev', 'pooled')}


def pct(xs):
    return round(100 * statistics.mean(xs), 1) if xs else None


def p50(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 1) if xs else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model-path')
    ap.add_argument('--mmproj')
    ap.add_argument('--runs', type=int, default=3, help='repeticiones de llm_tag (temperatura > 0)')
    args = ap.parse_args()

    schema = json.loads((MOD_A / 'data' / 'collapse_schema.json').read_text())
    names = set(schema['group_names'])
    scenarios = json.loads((MOD_A / 'data' / 'eval_scenarios.json').read_text())['scenarios']
    rep = Repertoire.load()

    # --- Módulo A ---
    from demo_emotion_detector import ONNX_PATH, TOK_PATH, EmotionDetector
    det_cfg = json.loads((ONNX_PATH.parent / 'detector_config.json').read_text())
    detector = EmotionDetector(str(ONNX_PATH), str(TOK_PATH), schema['group_names'], thresholds={},
                               min_tokens=det_cfg.get('min_tokens', 128), ema_alpha=det_cfg.get('ema_alpha', 0.40),
                               confidence_floor=0.0, use_gpu=False)   # igual que eval_active_model.py
    base = [{k: s[k] for k in ('id', 'lang', 'length', 'split', 'expected')} for s in scenarios]
    # Protocolo de eval_active_model.py (el de las cifras publicadas): push palabra por palabra,
    # flush y se toma la última emisión. classify() no sirve aquí: con textos de ≥128 tokens que
    # terminan en puntuación, la inferencia intermedia consume el buffer y, si queda bajo el
    # confidence_floor, no emite nada y devuelve None.
    last = []
    detector.on_emotion(last.append)
    mod_a = []
    for s, b in zip(scenarios, base):
        last.clear()
        t0 = time.perf_counter()
        detector.reset()
        words = s['text'].split(' ')
        for i, w in enumerate(words):
            detector.push(w + (' ' if i < len(words) - 1 else ''))
        detector.flush()
        ev = last[-1]
        mod_a.append(dict(b, pred=ev.emotion, confidence=round(ev.confidence, 3),
                          ms=round((time.perf_counter() - t0) * 1000, 2)))
    print(f'modulo_a  test_final {accuracy([r for r in mod_a if r["split"] == "test_final"])}  '
          f'pooled {accuracy(mod_a)}')

    # --- LLM ---
    cfg = LLMConfig.load()
    cfg = replace(cfg, model_path=args.model_path or cfg.model_path, mmproj_path=args.mmproj or cfg.mmproj_path)
    llm = LocalLLM(cfg, rep)

    # llm_cls: temperatura 0 y respuesta corta (se cambia la config del mismo motor ya cargado)
    llm.cfg = replace(cfg, temperature=0.0, max_tokens=8)
    system = cls_prompt(schema)
    llm_cls = []
    for s, b in zip(scenarios, base):
        raw, ttft, total = timed_stream(llm, [{'role': 'system', 'content': system},
                                              {'role': 'user', 'content': s['text']}])
        llm_cls.append(dict(b, pred=parse_label(raw, names), raw=raw.strip(), ttft_ms=ttft, ms=round(total, 1)))
    print(f'llm_cls   test_final {accuracy([r for r in llm_cls if r["split"] == "test_final"])}  '
          f'pooled {accuracy(llm_cls)}')

    # llm_tag: prompt de producción + regla <user:…>; el tag se lee aquí y el resto va al parser real
    llm.cfg = cfg
    system = build_system_prompt(cfg.persona, rep) + user_tag_rule(schema)
    llm_tag = []
    for run in range(args.runs):
        for s, b in zip(scenarios, base):
            raw, ttft, total = timed_stream(llm, [{'role': 'system', 'content': system},
                                                  {'role': 'user', 'content': format_user_message(s['text'], lang=s['lang'])}])
            m = USER_TAG_RE.match(raw)
            rest = raw[m.end():] if m else raw
            parser = EmotionTagParser(rep)
            outs = parser.feed(rest) + parser.finish()
            events = [o for o in outs if isinstance(o, EmotionEvent)]
            user = m.group(1).lower() if m and m.group(1).lower() in names else None
            lead = re.match(r'\s*<([a-z]+)(?::[0-9.]+)?>', rest)
            llm_tag.append(dict(b, run=run, pred=user or 'missing',
                                user_tag_ok=user is not None,
                                assistant_starts_with_tag=bool(lead and rep.resolve(lead.group(1)) is not None),
                                assistant_emotions=[e.emotion for e in events],
                                raw=raw.strip(), ttft_ms=ttft, ms=round(total, 1)))
        print(f'llm_tag   run {run}  test_final '
              f'{accuracy([r for r in llm_tag if r["split"] == "test_final" and r["run"] == run])}  '
              f'pooled {accuracy([r for r in llm_tag if r["run"] == run])}')

    per_run = [by_split([r for r in llm_tag if r['run'] == k]) for k in range(args.runs)]
    summary = {
        'modulo_a': by_split(mod_a) | {'latency_ms_p50': p50([r['ms'] for r in mod_a])},
        'llm_cls': by_split(llm_cls) | {'invalid_pct': pct([r['pred'] == 'invalid' for r in llm_cls]),
                                        'latency_ms_p50': p50([r['ms'] for r in llm_cls])},
        'llm_tag': {
            'accuracy_mean': {sp: round(statistics.mean(r[sp]['accuracy'] for r in per_run), 4)
                              for sp in ('test_final', 'dev', 'pooled')},
            'accuracy_per_run': {sp: [r[sp]['accuracy'] for r in per_run] for sp in ('test_final', 'dev', 'pooled')},
            'pooled_all_runs': breakdown(llm_tag),
            'user_tag_ok_pct': pct([r['user_tag_ok'] for r in llm_tag]),
            'assistant_starts_with_tag_pct': pct([r['assistant_starts_with_tag'] for r in llm_tag]),
            'ttft_ms_p50': p50([r['ttft_ms'] for r in llm_tag]),
            'total_ms_p50': p50([r['ms'] for r in llm_tag]),
        },
    }
    errors = Counter((r['expected'], r['pred']) for r in llm_tag if r['pred'] != r['expected'])
    summary['llm_tag']['top_confusions'] = [f'{e}→{p}: {n}' for (e, p), n in errors.most_common(8)]
    print('\n' + json.dumps({k: (v.get('accuracy_mean') or {sp: v[sp]['accuracy'] for sp in ('test_final', 'dev', 'pooled')})
                             for k, v in summary.items()}, indent=1))

    out_dir = HERE / 'results'
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    out = out_dir / f'{Path(cfg.model_path).stem}_{stamp}.json'
    out.write_text(json.dumps({
        'model_file': Path(cfg.model_path).name, 'mmproj_file': Path(cfg.mmproj_path).name if cfg.mmproj_path else None,
        'modulo_a_run': det_cfg.get('source_run'), 'temperature_llm_tag': cfg.temperature, 'runs': args.runs,
        'seed': cfg.seed, 'timestamp_utc': stamp, 'cls_prompt': cls_prompt(schema), 'user_tag_rule': user_tag_rule(schema),
        'summary': summary, 'modulo_a': mod_a, 'llm_cls': llm_cls, 'llm_tag': llm_tag,
    }, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'\nResultados: {out.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
