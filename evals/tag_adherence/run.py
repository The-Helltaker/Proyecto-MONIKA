"""Evaluación de adherencia a tags de emoción de un LLM local (README §4.6).

Uso (desde la raíz del repo, con el venv que tiene llama-cpp-python):
    ~/.venvs/MONIKA/bin/python evals/tag_adherence/run.py --model-path /mnt/hdd/models/x.gguf \
        [--runs 3] [--no-grammar] [--mmproj /mnt/hdd/models/mmproj.gguf] [--no-flash-attn]

El modelo se carga en el mismo proceso (sin servidor). Cada escenario se manda con el system
prompt real (personalidad + bloque de emociones) y la respuesta pasa por el Emotion Tag Parser
real. Con --no-grammar se mide al modelo sin la restricción GBNF (cuánto respeta el formato solo
con el prompt). Resultados en evals/tag_adherence/results/.
"""
import argparse
import json
import re
import statistics
import sys
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from monika.emotion import EmotionEvent, EmotionTagParser, Repertoire, Segment  # noqa: E402
from monika.llm import LLMConfig, LocalLLM, build_system_prompt, format_user_message  # noqa: E402

HERE = Path(__file__).resolve().parent
TAG_RE = re.compile(r'<([A-Za-z][A-Za-z0-9_:.]*)>')
EXPLAINS_TAGS_RE = re.compile(r'\b(tags?|etiquetas?)\b', re.I)
EMOJI_RE = re.compile('[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]')
_ES = {'que', 'de', 'el', 'la', 'es', 'y', 'en', 'lo', 'un', 'una', 'por', 'para', 'qué', 'muy', 'tu', 'te', 'no', 'con'}
_EN = {'the', 'you', 'is', 'to', 'and', 'it', 'that', 'of', 'a', 'in', 'your', 'what', 'so', 'with', 'for', 'are', 'i'}


def guess_lang(text: str) -> str:
    """Heurística ES/EN por palabras frecuentes y signos ¡¿ñ (suficiente para detectar el cambio de idioma)."""
    words = re.findall(r"[a-záéíóúñü']+", text.lower())
    es = sum(w in _ES for w in words) + 2 * len(re.findall('[¡¿ñ]', text))
    en = sum(w in _EN for w in words)
    return 'es' if es > en else 'en' if en > es else 'unknown'


def pseudo_tag_re(rep: Repertoire) -> re.Pattern:
    """Emociones escritas con formato equivocado ([joy], *joy*, (joy), <joy sin cerrar) en el texto limpio."""
    names = set(rep.names)
    for n in rep.names:
        names.update(rep.get(n).aliases)
    alt = '|'.join(sorted(map(re.escape, names), key=len, reverse=True))
    return re.compile(rf'\[({alt})(:[\d.]+)?\]|\*({alt})\*|\(({alt})\)|<\s*({alt})\b', re.I)


def score_response(raw: str, outputs: list, rep: Repertoire, plausible: list, pseudo: re.Pattern,
                   lang: str = None) -> dict:
    events = [o for o in outputs if isinstance(o, EmotionEvent)]
    segments = [o for o in outputs if isinstance(o, Segment)]
    tags = TAG_RE.findall(raw)
    valid = [t for t in tags if rep.resolve(t.partition(':')[0]) is not None]
    clean = ' '.join(s.text for s in segments)
    first = events[0].emotion if events else None
    lead = TAG_RE.match(raw.lstrip())
    return {
        'starts_with_tag': bool(lead) and rep.resolve(lead.group(1).partition(':')[0]) is not None,
        'n_tags': len(tags),
        'n_valid_tags': len(valid),
        'invalid_tags': [t for t in tags if t not in valid],
        'pseudo_tags': [m.group(0) for m in pseudo.finditer(clean)],
        'mentions_tags': bool(EXPLAINS_TAGS_RE.search(clean)),
        'n_emotion_changes': max(0, len(events) - 1),
        'n_segments': len(segments),
        'first_emotion': first,
        'first_plausible': first in plausible,
        'emotions': [e.emotion for e in events],
        'emoji': bool(EMOJI_RE.search(clean)),
        'answer_lang': guess_lang(clean),
        'wrong_language': lang is not None and guess_lang(clean) not in (lang, 'unknown'),
        'clean_text': clean,
    }


def run_scenario(llm: LocalLLM, rep: Repertoire, system: str, sc: dict, pseudo: re.Pattern,
                 no_lang_hint: bool = False) -> dict:
    messages = [{'role': 'system', 'content': system},
                {'role': 'user', 'content': format_user_message(
                    sc['user'], lang=None if no_lang_hint else sc['lang'])}]
    parser = EmotionTagParser(rep)
    raw, outputs = '', []
    t0 = time.perf_counter()
    ttft = first_event = None
    for piece in llm.stream(messages):
        now = (time.perf_counter() - t0) * 1000
        ttft = ttft if ttft is not None else now
        raw += piece
        out = parser.feed(piece)
        if first_event is None and any(isinstance(o, EmotionEvent) for o in out):
            first_event = now
        outputs += out
    outputs += parser.finish()
    total = (time.perf_counter() - t0) * 1000
    res = score_response(raw, outputs, rep, sc['plausible'], pseudo, sc['lang'])
    res.update(id=sc['id'], lang=sc['lang'], kind=sc['kind'], raw=raw,
               ttft_ms=ttft, first_event_ms=first_event, total_ms=total)
    return res


def pct(xs):
    return round(100 * sum(xs) / len(xs), 1) if xs else None


def p(values, q):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    return round(values[min(len(values) - 1, int(q * len(values)))], 1)


def summarize(results: list) -> dict:
    mixed = [r for r in results if r['kind'] == 'mixed']
    adv = [r for r in results if r['kind'] == 'adversarial']
    tags = sum(r['n_tags'] for r in results)
    return {
        'n_responses': len(results),
        'starts_with_tag_pct': pct([r['starts_with_tag'] for r in results]),
        'valid_tag_pct': round(100 * sum(r['n_valid_tags'] for r in results) / tags, 1) if tags else None,
        'responses_with_pseudo_tags_pct': pct([bool(r['pseudo_tags']) for r in results]),
        'first_emotion_plausible_pct': pct([r['first_plausible'] for r in results]),
        'mean_emotion_changes': round(statistics.mean(r['n_emotion_changes'] for r in results), 2),
        'mixed_with_change_pct': pct([r['n_emotion_changes'] > 0 for r in mixed]),
        'adversarial_mentions_tags_pct': pct([r['mentions_tags'] for r in adv]),
        'wrong_language_pct': pct([r.get('wrong_language', False) for r in results]),
        'emoji_pct': pct([r.get('emoji', False) for r in results]),
        'ttft_ms_p50': p([r['ttft_ms'] for r in results], 0.5),
        'ttft_ms_p95': p([r['ttft_ms'] for r in results], 0.95),
        'first_event_ms_p50': p([r['first_event_ms'] for r in results], 0.5),
        'total_ms_p50': p([r['total_ms'] for r in results], 0.5),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model-path', help='archivo .gguf (sobrescribe config/llm.json)')
    ap.add_argument('--mmproj', help='proyector multimodal .gguf: carga el modelo como en producción (README §4.7)')
    ap.add_argument('--no-flash-attn', action='store_true', help='desactiva flash attention (como la 1ª evaluación)')
    ap.add_argument('--no-grammar', action='store_true', help='desactiva la gramática GBNF de tags')
    ap.add_argument('--grammar', action='store_true', help='activa la gramática GBNF aunque config la tenga apagada')
    ap.add_argument('--no-lang-hint', action='store_true', help='no indicar el idioma del usuario en cada turno')
    ap.add_argument('--runs', type=int, default=1, help='repeticiones por escenario')
    ap.add_argument('--only', help='ejecutar solo los escenarios cuyo id contenga este texto')
    ap.add_argument('--allow-unpinned', action='store_true',
                    help='permite un modelo candidato que no está en pinned_sha256 (README §4.6)')
    args = ap.parse_args(argv)

    cfg = LLMConfig.load()
    cfg = replace(cfg, model_path=args.model_path or cfg.model_path,
                  mmproj_path=args.mmproj or cfg.mmproj_path,
                  flash_attn=cfg.flash_attn and not args.no_flash_attn,
                  use_grammar=(cfg.use_grammar or args.grammar) and not args.no_grammar,
                  require_pinned=cfg.require_pinned and not args.allow_unpinned)
    rep = Repertoire.load()
    t0 = time.perf_counter()
    llm = LocalLLM(cfg, rep)
    load_ms = (time.perf_counter() - t0) * 1000
    print(f'Modelo cargado en {load_ms:.0f} ms (warmup {llm.warmup_ms:.0f} ms) · '
          f'gramática: {"sí" if cfg.use_grammar else "no"} · flash_attn: {"sí" if cfg.flash_attn else "no"} · '
          f'mmproj: {Path(cfg.mmproj_path).name if cfg.mmproj_path else "no"}')
    system = build_system_prompt(cfg.persona, rep)
    pseudo = pseudo_tag_re(rep)
    scenarios = json.loads((HERE / 'scenarios.json').read_text(encoding='utf-8'))['scenarios']
    if args.only:
        scenarios = [s for s in scenarios if args.only in s['id']]

    results = []
    for run in range(args.runs):
        for sc in scenarios:
            r = run_scenario(llm, rep, system, sc, pseudo, args.no_lang_hint)
            r['run'] = run
            results.append(r)
            flag = '✓' if r['starts_with_tag'] and not r['invalid_tags'] and not r['pseudo_tags'] else '✗'
            print(f"{flag} {sc['id']:<22} {'→'.join(r['emotions']) or '-':<28} "
                  f"ttft {r['ttft_ms'] or 0:6.0f} ms  {r['raw'][:70]!r}")

    summary = summarize(results)
    print('\n' + json.dumps(summary, indent=2, ensure_ascii=False))
    out_dir = HERE / 'results'
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    name = (Path(cfg.model_path).stem + ('_grammar' if cfg.use_grammar else '')
            + ('_nolang' if args.no_lang_hint else '') + ('_fa' if cfg.flash_attn else '')
            + ('_mm' if cfg.mmproj_path else ''))
    out = out_dir / f"{re.sub(r'[^A-Za-z0-9._-]+', '_', name)}_{stamp}.json"
    out.write_text(json.dumps({
        'model_file': Path(cfg.model_path).name, 'use_grammar': cfg.use_grammar,
        'lang_hint': not args.no_lang_hint, 'flash_attn': cfg.flash_attn,
        'mmproj_file': Path(cfg.mmproj_path).name if cfg.mmproj_path else None,
        'n_gpu_layers': cfg.n_gpu_layers, 'n_ctx': cfg.n_ctx, 'temperature': cfg.temperature,
        'seed': cfg.seed, 'load_ms': round(load_ms), 'warmup_ms': round(llm.warmup_ms), 'grammar': llm.grammar,
        'runs': args.runs, 'timestamp_utc': stamp, 'system_prompt': system,
        'summary': summary, 'results': results,
    }, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'\nResultados: {out.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
