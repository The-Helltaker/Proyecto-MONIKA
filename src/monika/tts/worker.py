"""Proceso de voz externo (README §4.8): Kokoro y Chatterbox, que necesitan Python 3.12 / PyTorch.

Lo arranca monika.tts.engine.ExternalVoices con el intérprete y las rutas de config/tts.json ("external").
Protocolo por tubería, una línea JSON por mensaje (sin puertos ni archivos):
    → {"id": 1, "engine": "kokoro"|"chatterbox", "text": "...", "lang": "es", "voice": "ef_dora",
       "speed": 1.0, "exaggeration": 0.5, "ref": "/ruta/ref.wav" | null}
    ← {"id": 1, "ok": true, "wav": "<base64 WAV PCM16>", "ms": 812.3}   o   {"id": 1, "ok": false, "error": "..."}
Al arrancar escribe {"ready": true}. Los modelos se cargan la primera vez que se piden.
"""
import base64
import io
import json
import os
import sys
import time
import wave

PROTO = sys.stdout
sys.stdout = sys.stderr          # cualquier print de las librerías va a stderr, no al protocolo

CFG = json.loads(os.environ['MONIKA_TTS_WORKER_CFG'])
_kokoro = None
_cb = {'model': None, 'default': None, 'ref': None}


def to_wav(samples, sr: int) -> bytes:
    import numpy as np
    pcm = (np.clip(np.asarray(samples, dtype='float32').reshape(-1), -1.0, 1.0) * 32767).astype('<i2')
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())
    return buf.getvalue()


def kokoro(req):
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        _kokoro = Kokoro(CFG['kokoro_model'], CFG['kokoro_voices'])
    lang = 'es' if req.get('lang') == 'es' else 'en-us'
    samples, sr = _kokoro.create(req['text'], voice=req['voice'], speed=float(req.get('speed') or 1.0), lang=lang)
    return to_wav(samples, sr)


def chatterbox(req):
    import torch
    if _cb['model'] is None:
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        _cb['model'] = ChatterboxMultilingualTTS.from_local(CFG['chatterbox_dir'], 'cuda' if torch.cuda.is_available() else 'cpu')
        _cb['default'] = _cb['model'].conds
    m, ref = _cb['model'], req.get('ref')
    if ref != _cb['ref']:            # condicionamiento de voz: se calcula una vez por referencia
        if ref:
            m.prepare_conditionals(ref)
        else:
            m.conds = _cb['default']
        _cb['ref'] = ref
    ex = float(req.get('exaggeration') or 0.5)
    with torch.inference_mode():
        wav = m.generate(req['text'], language_id='es' if req.get('lang') == 'es' else 'en',
                         exaggeration=ex, cfg_weight=0.35 if ex > 0.6 else 0.5)
    return to_wav(wav.squeeze(0).cpu().numpy(), m.sr)


ENGINES = {'kokoro': kokoro, 'chatterbox': chatterbox}


def main():
    PROTO.write(json.dumps({'ready': True}) + '\n'); PROTO.flush()
    for line in sys.stdin:
        req = json.loads(line)
        t0 = time.perf_counter()
        try:
            wav = ENGINES[req['engine']](req)
            out = {'id': req.get('id'), 'ok': True, 'wav': base64.b64encode(wav).decode(),
                   'ms': round((time.perf_counter() - t0) * 1000, 1)}
        except Exception as e:  # noqa: BLE001 — se informa al proceso principal
            out = {'id': req.get('id'), 'ok': False, 'error': f'{type(e).__name__}: {e}'}
        PROTO.write(json.dumps(out) + '\n'); PROTO.flush()


if __name__ == '__main__':
    main()
