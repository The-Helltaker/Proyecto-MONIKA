"""Voz humana real: idioma de la respuesta y emoción por el tono (README §4.7, ESC-01 del Artifact 4).

Prepara los audios antes con evals/voice_real/prepare.py. Modelo, mmproj y hash: config/llm.json.

Parte A, idioma (FLEURS: las mismas 60 frases leídas en inglés y en español latinoamericano).
Prompt de producción, temperatura de config, 1 corrida. Variantes del texto que acompaña al audio:
  none     sin marca: lo que hace hoy producción con voz sin texto (demo_live, lang=None).
  oracle   '[idioma: English]' / '[idioma: español]' correcto: cota superior, exige saber el idioma.
  audio    '[idioma: el mismo del audio]': candidato que no necesita detector.
  detect   el mismo LLM identifica el idioma del audio (llamada corta, temperatura 0) y luego se usa la
           marca de 'oracle' con ese idioma. Candidato con un paso extra: se mide su costo.
  detect_strong  como detect, más una instrucción en el idioma detectado ('Reply in English.' /
           'Responde en español.'): el candidato de arreglo del Artifact 4 (ESC-01), sin saber el idioma.

Parte B, emoción por el tono (RAVDESS: 24 actores, la frase neutra "Kids are talking by the door"
con 7 emociones). El texto no dice nada: si el LLM acierta, lo saca del tono.
  cls       el LLM como clasificador con el audio (temperatura 0): ¿oye la emoción?
  cls_text  control: el mismo clasificador solo con la transcripción (sin audio).
  tag       prompt de producción + regla <user:clase> de evals/user_emotion (solo para medir), sin
            marca de idioma, como hoy en producción. Mide también el idioma de la respuesta y si la
            emoción del asistente cambia según el tono.

Uso: ~/.venvs/MONIKA/bin/python evals/voice_real/run.py --data-dir /mnt/hdd/datasets [--limit N]
"""
import argparse
import importlib.util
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
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))

from monika.emotion import EmotionEvent, EmotionTagParser, Repertoire  # noqa: E402
from monika.llm import LLMConfig, LocalLLM, build_system_prompt, format_user_message, user_content  # noqa: E402
from demo_monika import quiet_stderr  # noqa: E402

_spec = importlib.util.spec_from_file_location('user_emotion_run', ROOT / 'evals' / 'user_emotion' / 'run.py')
ue = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ue)

TAG_RE = re.compile(r'<[^>]*>')
WORD_RE = re.compile(r"[a-záéíóúüñ']+")
ES_WORDS = {'que', 'de', 'el', 'la', 'es', 'y', 'en', 'lo', 'un', 'una', 'por', 'para', 'qué', 'muy', 'tu', 'te',
            'no', 'con', 'me', 'mi', 'cómo', 'hoy', 'los', 'las', 'del', 'se', 'su', 'al', 'eso', 'esto', 'pero',
            'más', 'como', 'está', 'son', 'hay', 'también', 'sí', 'ya', 'muy', 'qué', 'gracias', 'interesante'}
EN_WORDS = {'the', 'you', 'is', 'to', 'and', 'it', 'that', 'of', 'a', 'in', 'your', 'what', 'so', 'with', 'for',
            'are', 'i', 'my', 'how', "i'm", "it's", 'this', 'be', 'have', 'was', 'they', 'but', 'not', 'on',
            'do', 'can', 'there', "that's", 'sounds', 'really', 'oh', 'wow', 'interesting'}
LANG_NAME = {'en': 'English', 'es': 'español'}
DETECT_PROMPT = ('Identify the language the user speaks in the audio. '
                 'Answer with only the code: en for English, es for Spanish.')
AUDIO_MARKER = '[idioma: el mismo del audio]'
LANG_INSTRUCTION = {'en': 'Reply in English.', 'es': 'Responde en español.'}


def reply_lang(text: str) -> str:
    words = WORD_RE.findall(TAG_RE.sub(' ', text).lower())
    es = sum(w in ES_WORDS for w in words) + 2 * sum(c in '¿¡ñ' for c in text)
    en = sum(w in EN_WORDS for w in words)
    if es == en:
        return 'unknown'
    return 'en' if en > es else 'es'


def first_assistant_emotion(raw: str, rep: Repertoire):
    parser = EmotionTagParser(rep)
    outs = parser.feed(raw) + parser.finish()
    ev = [o.emotion for o in outs if isinstance(o, EmotionEvent)]
    return ev[0] if ev else None


def timed(llm, messages):
    with quiet_stderr():
        return ue.timed_stream(llm, messages)


def pct(xs):
    xs = list(xs)
    return round(100 * sum(xs) / len(xs), 1) if xs else None


def p50(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 1) if xs else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--data-dir', type=Path, default=os.environ.get('MONIKA_VOICE_DATA'), required=False)
    ap.add_argument('--limit', type=int, help='solo los primeros N clips de cada corpus (prueba rápida)')
    ap.add_argument('--parts', default='AB', help='A (idioma), B (emoción) o AB')
    args = ap.parse_args()
    if not args.data_dir:
        ap.error('falta --data-dir (o MONIKA_VOICE_DATA)')
    clips = json.loads((args.data_dir / 'prepared' / 'manifest.json').read_text())['clips']
    fleurs = [c for c in clips if c['corpus'] == 'fleurs'][:args.limit and 2 * args.limit]
    ravdess = [c for c in clips if c['corpus'] == 'ravdess'][:args.limit]

    schema = json.loads((ROOT / 'Modulo A' / 'data' / 'collapse_schema.json').read_text())
    names = set(schema['group_names'])
    rep = Repertoire.load()
    cfg = LLMConfig.load()
    t0 = time.perf_counter()
    with quiet_stderr():
        llm = LocalLLM(cfg, rep)
    print(f'modelo listo en {(time.perf_counter() - t0):.1f} s (verificación {llm.verify_ms:.0f} ms)', flush=True)
    system = build_system_prompt(cfg.persona, rep)
    fast = replace(cfg, temperature=0.0, max_tokens=4)
    rows = []

    def audio_msg(c, text):
        return user_content(text, audio=[args.data_dir / c['path']])

    # ---------- Parte A: idioma ----------
    if 'A' in args.parts:
        for c in fleurs:
            base = {k: c[k] for k in ('id', 'corpus', 'lang', 'gender', 'duration_s')}
            # detect: paso corto de identificación
            llm.cfg = fast
            raw_d, _, det_ms = timed(llm, [{'role': 'system', 'content': DETECT_PROMPT},
                                           {'role': 'user', 'content': audio_msg(c, '')}])
            m = re.search(r'\b(en|es)\b', raw_d.lower())
            detected = m.group(1) if m else None
            llm.cfg = cfg
            turns = {'none': '', 'oracle': format_user_message('', lang=c['lang']),
                     'audio': AUDIO_MARKER,
                     'detect': format_user_message('', lang=detected) if detected else '',
                     'detect_strong': (format_user_message('', lang=detected) + '\n' + LANG_INSTRUCTION[detected])
                                      if detected else ''}
            for variant, text in turns.items():
                raw, ttft, total = timed(llm, [{'role': 'system', 'content': system},
                                               {'role': 'user', 'content': audio_msg(c, text)}])
                rl = reply_lang(raw)
                is_det = variant.startswith('detect')
                rows.append(dict(base, part='A', variant=variant, reply_lang=rl, ok=rl == c['lang'],
                                 detected=detected if is_det else None,
                                 detect_ms=round(det_ms, 1) if is_det else None,
                                 ttft_ms=ttft, ms=round(total, 1), raw=raw.strip()))
            last = [r for r in rows if r['id'] == c['id']]
            print(f"A {c['id']:28s} det={detected} " + ' '.join(f"{r['variant']}={r['reply_lang']}" for r in last),
                  flush=True)

    # ---------- Parte B: emoción por el tono ----------
    if 'B' in args.parts:
        cls_system = ue.cls_prompt(schema).replace('en su mensaje', 'en su mensaje de voz (tono y contenido)')
        llm.cfg = replace(cfg, temperature=0.0, max_tokens=8)
        raw_t, _, _ = timed(llm, [{'role': 'system', 'content': cls_system},
                                  {'role': 'user', 'content': ravdess[0]['transcript'] if ravdess else ''}])
        text_only_pred = ue.parse_label(raw_t, names)
        tag_system = system + ue.user_tag_rule(schema)
        for c in ravdess:
            base = {k: c[k] for k in ('id', 'corpus', 'lang', 'gender', 'actor', 'ravdess_emotion', 'expected')}
            llm.cfg = replace(cfg, temperature=0.0, max_tokens=8)
            raw, ttft, total = timed(llm, [{'role': 'system', 'content': cls_system},
                                           {'role': 'user', 'content': audio_msg(c, '')}])
            rows.append(dict(base, part='B', variant='cls', pred=ue.parse_label(raw, names),
                             ttft_ms=ttft, ms=round(total, 1), raw=raw.strip()))
            rows.append(dict(base, part='B', variant='cls_text', pred=text_only_pred))
            llm.cfg = cfg
            raw, ttft, total = timed(llm, [{'role': 'system', 'content': tag_system},
                                           {'role': 'user', 'content': audio_msg(c, '')}])
            m = ue.USER_TAG_RE.match(raw)
            user = m.group(1).lower() if m and m.group(1).lower() in names else None
            rest = raw[m.end():] if m else raw
            rows.append(dict(base, part='B', variant='tag', pred=user or 'missing',
                             assistant_first=first_assistant_emotion(rest, rep),
                             reply_lang=reply_lang(rest), ttft_ms=ttft, ms=round(total, 1), raw=raw.strip()))
            got = {r['variant']: r['pred'] for r in rows[-3:]}
            print(f"B {c['id']:28s} exp={c['expected']:9s} cls={got['cls']:9s} tag={got['tag']:9s} "
                  f"lang={rows[-1]['reply_lang']}", flush=True)

    # ---------- Resumen ----------
    summary = {}
    A = [r for r in rows if r['part'] == 'A']
    if A:
        summary['A_reply_language'] = {
            v: {lang: {'n': len(xs), 'correct_pct': pct(r['ok'] for r in xs),
                       'wrong_pct': pct(r['reply_lang'] not in (lang, 'unknown') for r in xs),
                       'unknown_pct': pct(r['reply_lang'] == 'unknown' for r in xs),
                       'ttft_ms_p50': p50(r['ttft_ms'] for r in xs)}
                for lang in ('en', 'es') for xs in [[r for r in A if r['variant'] == v and r['lang'] == lang]]}
            for v in ('none', 'oracle', 'audio', 'detect', 'detect_strong')}
        det = [r for r in A if r['variant'] == 'detect']
        summary['A_detect_step'] = {'accuracy_pct': pct(r['detected'] == r['lang'] for r in det),
                                    'ms_p50': p50(r['detect_ms'] for r in det),
                                    'by_lang': {l: pct(r['detected'] == l for r in det if r['lang'] == l)
                                                for l in ('en', 'es')}}
    B = [r for r in rows if r['part'] == 'B']
    if B:
        out = {}
        for v in ('cls', 'cls_text', 'tag'):
            xs = [r for r in B if r['variant'] == v]
            out[v] = {'n': len(xs), 'accuracy_pct': pct(r['pred'] == r['expected'] for r in xs),
                      'by_emotion': {e: pct(r['pred'] == e for r in xs if r['expected'] == e)
                                     for e in sorted({r['expected'] for r in xs})},
                      'by_gender': {g: pct(r['pred'] == r['expected'] for r in xs if r['gender'] == g)
                                    for g in ('female', 'male')},
                      'pred_distribution': dict(Counter(r['pred'] for r in xs).most_common())}
        tag = [r for r in B if r['variant'] == 'tag']
        out['tag']['reply_lang'] = dict(Counter(r['reply_lang'] for r in tag))
        out['tag']['assistant_first_by_expected'] = {
            e: dict(Counter(r['assistant_first'] for r in tag if r['expected'] == e).most_common())
            for e in sorted({r['expected'] for r in tag})}
        out['tag']['ttft_ms_p50'] = p50(r['ttft_ms'] for r in tag)
        out['chance_pct'] = round(100 / len({r['expected'] for r in B}), 1)
        out['confusion_cls'] = {f'{a}->{b}': n for (a, b), n in
                                Counter((r['expected'], r['pred']) for r in B if r['variant'] == 'cls').most_common()}
        summary['B_emotion_from_tone'] = out

    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    res = HERE / 'results'
    res.mkdir(exist_ok=True)
    path = res / f'voice_real_{Path(cfg.model_path).stem}_{stamp}.json'
    path.write_text(json.dumps({'model': Path(cfg.model_path).name, 'mmproj': Path(cfg.mmproj_path).name,
                                'temperature': cfg.temperature, 'seed': cfg.seed, 'limit': args.limit,
                                'detect_prompt': DETECT_PROMPT, 'audio_marker': AUDIO_MARKER,
                                'summary': summary, 'rows': rows}, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f'→ {path}')


if __name__ == '__main__':
    main()
