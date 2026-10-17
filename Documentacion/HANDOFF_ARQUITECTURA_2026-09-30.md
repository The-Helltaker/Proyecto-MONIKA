# MONIKA — Handoff: cambio de arquitectura de emociones (2026-09-30)

> Documento para poner al día a otra sesión o chat. Es autocontenido. Última actualización: 2026-10-01.
> La fuente de verdad detallada es `README.md` (§3.1, §4.1, §4.5, §9) y `CLAUDE.md`.

## 1. Contexto mínimo

**MONIKA** es un asistente de voz con avatar holográfico, 100% local (LLM GGUF, STT Whisper, TTS
Kokoro/StyleTTS2, avatar 3D). Es un proyecto de clase (Universidad Galileo). Los módulos de IA son:

- **Módulo A**: emoción en texto (implementado).
- **Módulo B**: lip sync (diseñado).
- **Módulo C**: emoción en la voz (diseñado).
- **CV-A / CV-B**: visión opcional.

El Módulo A ya está **entrenado, cuantizado, evaluado y documentado en un paper**.

## 2. La decisión

| | Antes | Ahora |
|---|---|---|
| Emoción del **asistente** | El Módulo A clasificaba el texto que genera el LLM y mandaba un `EmotionEvent` al Avatar y al TTS | El **LLM la declara** con **tags inline** en su respuesta |
| **Módulo A** | Clasificador de la salida del LLM (streaming push/flush) | Clasificador de la emoción del **usuario** (texto escrito o transcripción del STT) |
| Personalidad del asistente | `set_personality()` con logit_bias para corregir el distribution shift | Vive en el **system prompt** del LLM; `set_personality()` queda como legado |

**Por qué:**
1. El LLM ya sabe qué emoción quiere expresar. El tag sale en el primer token del segmento, mientras que
   el clasificador necesitaba ~128 tokens y acierta ~60–67%.
2. La emoción puede cambiar **dentro de un mismo mensaje** (`<joy> … <neutral> …`).
3. El repertorio se **amplía sin reentrenar**, igual que se agrega una tool a la lista.
4. La emoción del usuario el LLM **no la da gratis**, y GoEmotions (texto humano de Reddit) se parece más
   a lo que escribe un usuario que a lo que genera un asistente. Así no se desperdicia el Módulo A.

## 3. Nuevo flujo

```
Usuario ─ voz ─► STT ─► texto del usuario ◄─ texto escrito
   │                        ├─► Módulo A (emoción texto) ─┐
   └─ audio ─► Módulo C (emoción voz) ───────────────────►├─ Fusión A+C (pendiente)
                                                          │   gate: conf ≥ 0.65 y ≠ neutral
                            ▼                             ▼
                          LLM  ◄── texto + "el usuario parece X"     ◄─► Orquestador ◄─► Tools
                            │ stream: "<joy> ¡Claro! <curiosity:0.6> ¿Para qué…?"
                            ▼
                  Emotion Tag Parser  ◄── config/emotions.json
                   ├─ segmentos de texto limpio + emoción ─► TTS ─► audio ─► Módulo B (visemas)
                   └─ EmotionEvent(assistant_tag) ─────────► Avatar Controller ─► Render 3D
Módulos A/C ─ EmotionEvent(user_text/user_voice) ─► Avatar Controller (reacción empática)
Orquestador ─ estado de tool activa ─► Avatar Controller
```

Diagramas: `Documentacion/arquitectura_sistema_asistente_avatar_v6.svg` y
`Documentacion/module_a_user_emotion.svg`. Los v5 y `module_a_updated_dual_output.svg` son históricos.

## 4. Contratos

**Tag del LLM**
- `<emocion>` o `<emocion:0.0–1.0>` (intensidad; por defecto 1.0) al inicio de cada segmento.
- Aplica hasta el siguiente tag o hasta el fin del turno. Si la respuesta empieza sin tag → `neutral`.
- Los tags **nunca** llegan al TTS ni a los subtítulos (el parser los quita).
- Las tool calls no llevan tags.
- Los mensajes del asistente se guardan en el historial **con** sus tags.
- Si el usuario escribe `<anger>`, es texto normal: el parser solo procesa la salida del LLM.

**`config/emotions.json`** (fuente única del repertorio; borrador con las 10 clases actuales)
- Por emoción: `enabled`, `description` (va al system prompt), `aliases` (los normaliza el parser),
  `avatar` (preset de expresión) y `tts` (`speed`, `pitch`).
- Globales: `default: "neutral"` y `min_hold_ms: 1500` (anti-parpadeo en el Avatar).
- Regla: una emoción solo se habilita si existe su expresión en el avatar y su estilo en el TTS. Agregar
  emociones no requiere reentrenar.

**`EmotionEvent` común**
```json
{"emotion": "str", "confidence": 0.0, "timestamp_ms": 0.0,
 "source": "assistant_tag | user_text | user_voice"}
```
Para `assistant_tag`, `confidence` es la intensidad del tag. Ya implementado (`src/monika/emotion/events.py`; el detector usa `source="user_text"` por defecto).

**Módulo A**
- `detector.classify(text) -> EmotionEvent`: **implementada**, equivale a `push(text)` + `flush()`.
- `push(chunk)` / `flush()`: existentes. Se conservan para STT incremental y como **fallback** (clasificar
  el texto del LLM si este no emite ningún tag en el turno).
- Inyección al LLM solo si `confidence ≥ 0.65` y la emoción no es `neutral`. El LLM la trata como pista.

**Robustez del Tag Parser**
- Tags partidos entre tokens (`<jo` + `y>`): buffer desde `<` con largo máximo.
- Tags inválidos: se resuelven por alias; si no hay coincidencia → `neutral` + log.
- Opcional: gramática GBNF en llama.cpp para restringir los tags al repertorio.
- Few-shot en el system prompt para LLMs pequeños.
- Cada segmento se corta además por oración, para que el TTS arranque sin esperar al siguiente tag.

**Uso del código implementado** (`src/monika/emotion/`, solo stdlib)
```python
from monika.emotion import Repertoire, EmotionTagParser, build_emotion_instructions
rep = Repertoire.load()                    # config/emotions.json (o $MONIKA_EMOTIONS_CONFIG)
system_prompt_block = build_emotion_instructions(rep)
parser = EmotionTagParser(rep)
parser.on_emotion(avatar.set_emotion)      # EmotionEvent(source="assistant_tag"), antes del texto
parser.on_segment(tts.speak)               # Segment(text, emotion, intensity), por tag y por oración
for token in llm_stream: parser.feed(token)
parser.finish()                            # fin del turno: vacía y reinicia
```
Tests: `python -m unittest discover -s tests` (desde la raíz; requiere `src/` en el path, ya lo agregan los tests).

## 5. Estado del Módulo A (cifras vigentes, sin cambios)

- Modelo activo: `distilbert-base-multilingual-cased`, run `..._20260612_003247`, ONNX INT8 en
  `Modulo A/onnx/`. 10 clases, EN+ES (GoEmotions + traducción `mrm8488/go_emotions-es-mt`).
- Test F1-macro **0.544** (n=10,824).
- Set manual de 60 escenarios (relatos humanos en primera persona, es decir, el mismo registro que un
  usuario): test_final **60.0%**, pooled **66.7%**.
- INT8 ≈ FP32 (0 pp en test_final), ~3–4× más rápido. Latencia e2e p95 **3.1 ms**.
- `thresholds = {}` en producción. El viejo `disgust=0.68` era del baseline inglés y **no se aplica**.
- La clase `EmotionDetector` vive en `Modulo A/demo_emotion_detector.py` (todavía no se movió a `src/`).

## 6. Qué ya se actualizó (commits en `master`)

- `c660078`: arquitectura v1.4 en `README.md`, más `CLAUDE.md`, `Modulo A/context.md` y
  `config/emotions.json`.
- `1fcbf86`: paper `Modulo A/main.tex` reenfocado a la emoción del usuario. El título ahora es
  "Real-Time Emotion Detection from User Text for Empathetic Avatar Control…". Las cifras no cambian.
- `fdf9865`: diagramas v6 y `module_a_user_emotion.svg`, más este handoff.
- `78e3029`: presentación `Documentacion/MONIKA_presentacion_v2.pptx`.
- `78b39c3`: Emotion Tag Parser en `src/monika/emotion/` + `classify()` en el detector (19 tests).
- Último commit: `Documentacion/Arquitectura_Asistente_Holografico_v5.docx` (generado desde el README), notas de
  cambio de rol en el Notebook 03 y en el demo.

## 7. Pendiente

**Documentación**: al día. Vigentes: `README.md` (v1.4), `Arquitectura_Asistente_Holografico_v5.docx`,
diagramas v6 y `module_a_user_emotion.svg`, `MONIKA_presentacion_v2.pptx`, `Modulo A/main.tex`. Solo históricos:
el `.docx` v4, los SVG v5 y `module_a_updated_dual_output.svg`, `MONIKA_presentacion.pptx` y los `old_*` del paper.
El código del Notebook 03 sigue escrito para el rol viejo; tiene una nota al inicio que lo aclara.

**Código**
1. ~~Emotion Tag Parser y generador del system prompt~~ **hecho** (2026-10-01): `src/monika/emotion/`
   (`tag_parser.py`, `repertoire.py`, `prompt.py`, `events.py`), 19 tests en `tests/test_emotion_tags.py`
   (`python -m unittest discover -s tests`).
2. ~~`classify(text)` + `source`~~ **hecho** en `demo_emotion_detector.py`; falta moverlo a `src/` y unificar
   su `EmotionEvent` con `src/monika/emotion/events.py`.
3. **LLM local** (2026-10-01). **Decisión: el LLM corre dentro del mismo proceso** con llama-cpp-python 0.3.36
   (backend Vulkan, compilado sin sudo; receta en CLAUDE.md), **sin servidor ni puertos**, por los 3 pilares.
   README §4.6. `src/monika/llm/`: `LocalLLM` (warmup de GPU al cargar), `ThinkFilter`, `build_system_prompt`,
   `format_user_message(text, emoción, lang)` (idioma por turno + gate 0.65). Medido en `evals/tag_adherence/`
   (22 escenarios × 3): la gramática GBNF no mejora el formato y es 3–5× más lenta → **apagada por defecto**;
   sin `[idioma: …]` por turno, 77–97% de respuestas a inglés salían en español → con él, 0%. Finalistas:
   **Gemma 4 E4B Q4_0** (TTFT 52 ms, 94% plausible, 3.7 GB VRAM) y **Qwen3.5-4B Q4_K_M** (TTFT 170 ms, 91%,
   3.3 GB). Qwen3.5-2B descartado. Modelos en `/mnt/hdd/models`. Falta fijar `model_path` (decisión del usuario).
3b. **Entrada multimodal nativa** (README §4.7, decisión 2026-10-01; código 2026-10-16): `mmproj_path` y
   `flash_attn` en `config/llm.json`; `user_content(texto, images=[…], audio=[…])` en `src/monika/llm/media.py`;
   warmup de texto, imagen y audio. Los turnos de solo texto evitan el `MTMDChatHandler` (vacía la KV cache en cada
   llamada: +190 ms de TTFT). La evaluación de tags se repitió con flash attention y mmproj: misma calidad, TTFT p50
   59 ms. `demo_monika.py --mmproj …` acepta `/imagen` y `/audio`. Falta: video en `src/`, medir con voz real el idioma
   de la respuesta sin `[idioma: …]` y la emoción del usuario en voz, VAD.
3c. **Módulo A fuera del flujo** (2026-10-16, decisión del usuario, README §4.1 y §4.5): el LLM percibe la emoción
   del usuario y la refleja en su propia emoción. Medido en `evals/user_emotion/` sobre los 60 escenarios: LLM 92%
   (test_final 90%) contra 68% (65%) del Módulo A. Se eliminó la inyección `[emoción del usuario: …]`.
   `demo_monika.py` ya no carga el Módulo A. El tag `<user:clase>` estuvo en producción un día y **se quitó el
   2026-10-17** (decisión del usuario): ningún módulo lo usaba. Sin él la evaluación de tags vuelve a 100% de mixtos
   con cambio y un `<anger>` escrito por el usuario ya no sesga la respuesta. Pendiente: mensajes cortos y
   ambiguos, voz real, y considerar tags de cierre.
4. El demo (`demo_emotion_detector.py`) sigue mostrando personalidades del asistente (legado, anotado).
5. Entorno: `~/.venvs/MONIKA` (citado en CLAUDE.md) no existe; hay que recrearlo con
   `onnxruntime transformers numpy pandas matplotlib` para correr el demo o la evaluación con el modelo real.

**Decisiones abiertas**
- Repertorio final: ¿agregar `surprise`, `pride`, `playful`, `embarrassment`…? Depende de los assets del
  avatar y del TTS.
- Mapear los parámetros `tts` al TTS elegido. Kokoro no tiene estilos emocionales nativos.
- Regla de fusión entre A (texto) y C (voz).
- Elegir el LLM local con los resultados de `evals/tag_adherence/`.
- Ampliar el set manual con mensajes cortos dirigidos al asistente y con transcripciones de STT.

## 8. Reglas del proyecto que aplican

- **Tres pilares (regla principal):** toda decisión se justifica por (1) seguridad de los datos del usuario,
  (2) velocidad y (3) calidad de respuesta. La latencia se mide, no se supone. Nada de defaults sin justificar.
- Ningún cambio de interfaz sin documentarlo primero en `README.md`, con fecha y razón.
- No se hardcodean rutas ni credenciales; todo va en config o en variables de entorno.
- El sistema base (sin CV) debe funcionar siempre.
- Latencia de evaluación no determinista: no volver a correr `eval_active_model.py` completo si no hace
  falta, porque sobrescribe las latencias citadas en el paper (usar `--render-only`).
