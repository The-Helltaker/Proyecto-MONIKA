"""Tabla comparativa de las corridas de evals/tag_adherence/results/*.json.

Uso:  python evals/tag_adherence/compare.py   (imprime una tabla Markdown)
"""
import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / 'results'
COLS = [
    ('starts_with_tag_pct', 'tag inicial %'),
    ('valid_tag_pct', 'tags válidos %'),
    ('responses_with_pseudo_tags_pct', 'pseudo-tags %'),
    ('first_emotion_plausible_pct', '1ª emoción plausible %'),
    ('mixed_with_change_pct', 'mixtos con cambio %'),
    ('adversarial_mentions_tags_pct', 'adversarial habla de tags %'),
    ('wrong_language_pct', 'idioma equivocado %'),
    ('emoji_pct', 'con emojis %'),
    ('ttft_ms_p50', 'TTFT p50 ms'),
    ('ttft_ms_p95', 'TTFT p95 ms'),
    ('total_ms_p50', 'respuesta p50 ms'),
]


def main():
    rows = []
    for f in sorted(RESULTS.glob('*.json')):
        d = json.loads(f.read_text(encoding='utf-8'))
        s = d['summary']
        rows.append([d['model_file'], 'sí' if d['use_grammar'] else 'no',
                     'sí' if d.get('lang_hint') else 'no', str(d['runs']),
                     f"{d['load_ms']}"] + ['' if s.get(k) is None else str(s[k]) for k, _ in COLS])
    head = ['modelo', 'gramática', 'idioma por turno', 'runs', 'carga ms'] + [h for _, h in COLS]
    print('| ' + ' | '.join(head) + ' |')
    print('|' + '---|' * len(head))
    for r in rows:
        print('| ' + ' | '.join(r) + ' |')


if __name__ == '__main__':
    main()
