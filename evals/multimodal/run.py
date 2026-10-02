"""Prueba multimodal del LLM local: imagen, audio y video (por frames) con llama-cpp-python.

Objetivo: ver si el LLM puede cubrir con sus capacidades nativas lo que haría un módulo aparte
(STT, visión). Gemma 4 E4B acepta texto, imagen y audio (≤30 s); el video entra como frames a 1 fps.

Uso (desde la raíz del repo):
    ~/.venvs/MONIKA/bin/python evals/multimodal/run.py --model-path <modelo.gguf> \
        --mmproj <mmproj.gguf> --media-dir <dir> [--no-flash-attn]

El proyector multimodal (mmproj) es un archivo aparte; para Gemma 4 E4B:
    https://huggingface.co/ggml-org/gemma-4-E4B-it-GGUF  →  mmproj-gemma-4-E4B-it-Q8_0.gguf

Media de prueba (no versionada), en --media-dir:
    grafica.png      Modulo A/figures/fig05_collapsed_distribution.png
    voz_es_20s.wav   20 s de "Es-Violeta Parra-article.ogg" (Wikimedia Commons, Wikipedia grabada):
                     ffmpeg -t 20 -i <ogg> -ar 16000 -ac 1 voz_es_20s.wav
    voz_en.wav       /usr/share/sounds/alsa/Front_Center.wav ("Front center")
    frame_NN.jpg     10 s de un video a 1 fps: ffmpeg -i <video> -t 10 -vf fps=1,scale=640:-1 frame_%02d.jpg
Las pruebas cuyo archivo falte se omiten.

Hallazgo (2026-10-01, RTX 4060 Ti, Vulkan): sin flash attention el encoder de visión pide un
bloque de 2.35 GB y falla (ErrorOutOfDeviceMemory); con flash attention funciona.
"""
import argparse
import base64
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

MIME = {'.png': 'image/png', '.jpg': 'image/jpeg', '.wav': 'audio/wav'}


def uri(p: Path) -> str:
    return f'data:{MIME[p.suffix]};base64,' + base64.b64encode(p.read_bytes()).decode()


def vram_mib() -> int:
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True).stdout
        return int(out.split()[0])
    except (OSError, ValueError, IndexError):
        return 0


def ask(llm, title, files, prompt, system=None):
    if any(not f.is_file() for f in files):
        print(f'\n### {title}\n(omitida: falta {next(f.name for f in files if not f.is_file())})')
        return
    content = [{'type': 'image_url', 'image_url': {'url': uri(f)}} for f in files]
    content.append({'type': 'text', 'text': prompt})
    msgs = ([{'role': 'system', 'content': system}] if system else []) + [{'role': 'user', 'content': content}]
    t0, ttft, out = time.perf_counter(), None, []
    try:
        for ch in llm.create_chat_completion(messages=msgs, stream=True, temperature=0.2, max_tokens=300):
            piece = (ch['choices'][0].get('delta') or {}).get('content') or ''
            if piece and ttft is None:
                ttft = time.perf_counter() - t0
            out.append(piece)
    except Exception as e:  # noqa: BLE001
        print(f'\n### {title}\nERROR: {type(e).__name__}: {e}')
        return
    print(f'\n### {title}  (1er token {ttft or 0:.2f} s · total {time.perf_counter() - t0:.2f} s)')
    print(''.join(out).strip(), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model-path', required=True)
    ap.add_argument('--mmproj', required=True)
    ap.add_argument('--media-dir', required=True, type=Path)
    ap.add_argument('--no-flash-attn', action='store_true', help='reproduce el fallo de memoria del encoder de visión')
    args = ap.parse_args()

    from llama_cpp import Llama
    from llama_cpp.llama_chat_format import Gemma4ChatHandler
    from monika.emotion import Repertoire
    from monika.llm import LLMConfig, build_system_prompt

    media = args.media_dir
    base = vram_mib()
    t0 = time.perf_counter()
    handler = Gemma4ChatHandler(clip_model_path=args.mmproj, verbose=False)
    llm = Llama(model_path=args.model_path, chat_handler=handler, n_gpu_layers=-1, n_ctx=8192,
                seed=42, verbose=False, flash_attn=not args.no_flash_attn)
    ask(llm, 'warmup (texto)', [], 'hola')
    print(f'Carga + warmup: {time.perf_counter() - t0:.1f} s · VRAM extra: {vram_mib() - base} MiB · '
          f'audio soportado: {bool(handler._mtmd_cpp.mtmd_support_audio(handler.mtmd_ctx))} · '
          f'flash_attn: {not args.no_flash_attn}')

    ask(llm, 'IMAGEN: gráfica del proyecto', [media / 'grafica.png'],
        'Describe brevemente esta gráfica: qué muestra y cuál es la categoría más grande.')
    ask(llm, 'AUDIO ES (20 s, Wikipedia grabada)', [media / 'voz_es_20s.wav'],
        'Transcribe exactamente lo que se dice en este audio.')
    ask(llm, 'AUDIO EN (1 s)', [media / 'voz_en.wav'], 'Transcribe this audio.')
    frames = sorted(media.glob('frame_*.jpg'))
    if frames:
        ask(llm, f'VIDEO ({len(frames)} frames, 1 fps)', frames,
            'Estas imágenes son frames consecutivos de un video, uno por segundo. ¿Qué pasa en el video?')

        system = build_system_prompt(LLMConfig.load().persona, Repertoire.load())
        ask(llm, 'MONIKA + imagen (persona y tags reales)', [frames[len(frames) // 2]],
            '[idioma: español]\n¡Mira el fondo de pantalla que me puse! ¿Te gusta?', system=system)


if __name__ == '__main__':
    main()
