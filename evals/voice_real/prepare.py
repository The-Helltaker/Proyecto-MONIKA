"""Prepara los audios de voz humana real para evals/voice_real/run.py (README §4.7).

Corpus públicos, descargados aparte (no se versionan):
  FLEURS (google/fleurs, CC BY 4.0): data/{en_us,es_419}/dev.tsv y audio/dev.tar.gz extraído.
      Las mismas frases leídas en inglés y en español latinoamericano: mide el idioma de la respuesta.
  RAVDESS (zenodo 1188976, CC BY-NC-SA 4.0): Audio_Speech_Actors_01-24.zip extraído en audio/.
      24 actores dicen dos frases neutras con 8 emociones: mide si la emoción llega por el tono.

Selección (fija, sin azar):
  FLEURS  las primeras N frases (por id) con audio ≤ 30 s en los dos idiomas; un clip por frase e idioma,
          alternando el género del hablante cuando hay opción.
  RAVDESS frase 01, repetición 01, intensidad fuerte (neutral solo tiene normal), 7 emociones
          (se excluye 'calm', que no existe en el esquema de 10 clases), 24 actores = 168 clips.
Todo se convierte a WAV 16 kHz mono PCM16 (lo que entrega un micrófono) en <data-dir>/prepared/.

Uso: ~/.venvs/MONIKA/bin/python evals/voice_real/prepare.py --data-dir /mnt/hdd/datasets [--n-fleurs 60]
"""
import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

RAVDESS_EMOTION = {'01': 'neutral', '03': 'joy', '04': 'sadness', '05': 'anger',
                   '06': 'fear', '07': 'disgust', '08': 'curiosity'}   # 08 surprised → curiosity (collapse_schema)
RAVDESS_NAME = {'01': 'neutral', '03': 'happy', '04': 'sad', '05': 'angry',
                '06': 'fearful', '07': 'disgust', '08': 'surprised'}
FLEURS_LANGS = {'en_us': 'en', 'es_419': 'es'}
MAX_S = 30.0


def convert(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(src), '-ac', '1', '-ar', '16000',
                        '-c:a', 'pcm_s16le', str(dst)], check=True)


def fleurs_rows(root: Path, code: str):
    with open(root / code / 'dev.tsv', encoding='utf-8') as fh:
        for r in csv.reader(fh, delimiter='\t', quoting=csv.QUOTE_NONE):
            # id, archivo, transcripción, normalizada, caracteres, n_muestras (16 kHz), género
            yield {'sid': int(r[0]), 'file': r[1], 'text': r[2], 'dur': int(r[5]) / 16000, 'gender': r[6]}


def prepare_fleurs(data: Path, out: Path, n: int):
    root = data / 'fleurs'
    by_lang = {}
    for code in FLEURS_LANGS:
        rows = {}
        for r in fleurs_rows(root, code):
            if r['dur'] <= MAX_S and (root / code / 'dev' / r['file']).exists():
                rows.setdefault(r['sid'], []).append(r)
        by_lang[code] = rows
    common = sorted(set.intersection(*(set(v) for v in by_lang.values())))[:n]
    clips = []
    for i, sid in enumerate(common):
        want = ('FEMALE', 'MALE')[i % 2]
        for code, lang in FLEURS_LANGS.items():
            cands = sorted(by_lang[code][sid], key=lambda r: (r['gender'] != want, r['file']))
            r = cands[0]
            rel = Path('prepared') / 'fleurs' / code / r['file']
            convert(root / code / 'dev' / r['file'], data / rel)
            clips.append({'id': f'fleurs_{code}_{sid}', 'corpus': 'fleurs', 'lang': lang, 'sentence_id': sid,
                          'gender': r['gender'].lower(), 'duration_s': round(r['dur'], 2),
                          'path': str(rel), 'transcript': r['text']})
    return clips


def prepare_ravdess(data: Path):
    root = data / 'ravdess' / 'audio'
    clips = []
    for actor in range(1, 25):
        for code, expected in RAVDESS_EMOTION.items():
            intensity = '01' if code == '01' else '02'
            name = f'03-01-{code}-{intensity}-01-01-{actor:02d}.wav'
            src = root / f'Actor_{actor:02d}' / name
            rel = Path('prepared') / 'ravdess' / name
            convert(src, data / rel)
            clips.append({'id': f'ravdess_{actor:02d}_{RAVDESS_NAME[code]}', 'corpus': 'ravdess', 'lang': 'en',
                          'actor': actor, 'gender': 'male' if actor % 2 else 'female',
                          'ravdess_emotion': RAVDESS_NAME[code], 'expected': expected,
                          'path': str(rel), 'transcript': 'Kids are talking by the door.'})
    return clips


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--data-dir', required=True, type=Path)
    ap.add_argument('--n-fleurs', type=int, default=60)
    args = ap.parse_args()
    clips = prepare_fleurs(args.data_dir, args.data_dir, args.n_fleurs) + prepare_ravdess(args.data_dir)
    man = args.data_dir / 'prepared' / 'manifest.json'
    man.write_text(json.dumps({'format': 'wav 16 kHz mono pcm_s16le', 'clips': clips}, ensure_ascii=False, indent=1))
    by = {}
    for c in clips:
        by[(c['corpus'], c['lang'])] = by.get((c['corpus'], c['lang']), 0) + 1
    print(f'{len(clips)} clips → {man}', by, file=sys.stderr)


if __name__ == '__main__':
    main()
