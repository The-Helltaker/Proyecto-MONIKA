# Holographic Assistant — Architecture Overview

> Asistente de voz con avatar holográfico, 100% local. Este documento es un resumen de la arquitectura del sistema. La documentación completa vive en `docs/Arquitectura_Asistente_Holografico.docx`.

---

## Visión general

El sistema es un asistente de voz con avatar 3D que corre completamente en local, sin depender de servicios en la nube para el procesamiento de datos del usuario. La meta final es un dispositivo físico autónomo con micrófono, pantalla holográfica y cámara opcional.

**Principios de diseño:**
- **Privacidad total** — los datos del usuario nunca salen del dispositivo.
- **Modularidad estricta** — cada módulo tiene inputs/outputs bien definidos y puede reemplazarse sin tocar los demás.
- **Hardware modesto** — diseñado para correr en un embebido realista, no en servidores.
- **Streaming por chunks** — todos los módulos procesan en tiempo real para minimizar latencia percibida.
- **CV opcional** — la arquitectura base funciona sin cámara; los módulos de visión se conectan sin modificar el núcleo.

---

## Fases del proyecto

| Fase | Estado | Descripción |
|------|--------|-------------|
| 1 — Software | 🟡 En progreso | Implementación y validación de módulos de IA en entorno virtual |
| 2 — Hardware | ⬜ Pendiente | Integración en dispositivo físico con hologramas, micrófono y cámara |
| 3 — Producto | ⬜ Pendiente | Versión comercial con marketplace de modelos, voces y personalidades |

---

## Arquitectura del sistema

```
[ CV-A: Cámara ]  [ CV-B: Pantalla PC ]   ← opcionales
        └──────────────┘
                │ (contexto visual)
                ▼
     [ Usuario habla / escribe ]
        │                  │
        │ (audio)           │ (texto)
        ▼                  ▼
  [ Módulo C ]        [ STT ]
  Emoción voz    Voz → Texto
        │                  │
        │ principal         ▼
        └──────────► [ LLM ] ◄─── resultado de herramientas
                        │    └──► [ Orquestador ] ──► [ Herramientas externas ]
                        │              │ tool activa
                        ▼              │
                    [ TTS ] ◄── [ Módulo A: Emoción en texto ]
                    Texto → Voz    │           │
                        │          │ tono      │ expresión
                        ▼          ▼           ▼
                  [ Módulo B ]  [ Avatar Controller ]
                   Lip sync     Orquesta el modelo 3D
                        └──────────────┘
                                │
                                ▼
                       [ Render — Modelo 3D ]
```

---

## Módulos

### Módulo A — Detección de emociones en texto
> **Estado: 🟡 En progreso — Notebook 01 completado**

Clasifica la emoción predominante del texto generado por el LLM y distribuye el resultado a dos destinos: el Avatar Controller (expresión visual) y el TTS Engine (tono de voz).

| Campo | Detalle |
|-------|---------|
| Input | `detector.push(chunk: str)` — streaming, no bloqueante |
| Output | `{"emotion": str, "confidence": float}` |
| Destinos | Avatar Controller + TTS Engine |
| Modelo | DistilBERT fine-tuneado + ONNX Runtime INT8 |
| Dataset | GoEmotions (Google Research, ACL 2020) — 58k ejemplos |
| Clases | 12 (colapsadas desde las 28 originales) |

**Clases finales:** `joy` · `love` · `admiration` · `pride` · `optimism` · `curiosity` · `surprise` · `sadness` · `anger` · `disgust` · `fear` · `neutral`

**Timing con TTS:** el Módulo A procesa los primeros chunks (~15–40ms con ONNX) y emite la etiqueta *antes* de que el TTS arranque la síntesis. Solo se bloquea el inicio de la síntesis, no el pipeline completo.

**Avances:**
- [x] Notebook 01 — pipeline de datos completado
- [x] Esquema de colapso 28 → 12 clases definido empíricamente
- [x] Artefactos generados: splits `.parquet`, `collapse_schema.json`, figuras para el paper
- [ ] Notebook 02 — fine-tuning de DistilBERT (próximo paso)

---

### Módulo B — Lip Sync
> **Estado: ⬜ Pendiente**

Sincroniza el movimiento de boca del avatar con el audio generado por el TTS, prediciendo visemas frame a frame.

| Campo | Detalle |
|-------|---------|
| Input | Audio del TTS |
| Output | Secuencia de visemas → Avatar Controller |
| Enfoque | Visemas deterministas (ligero) o Wav2Lip (pesado) |

---

### Módulo C — Detección de emociones en voz del usuario
> **Estado: ⬜ Pendiente**

Detecta el estado emocional del usuario desde su audio, *antes* de la transcripción. La emoción detectada se inyecta en el system prompt del LLM para que adapte su respuesta.

| Campo | Detalle |
|-------|---------|
| Input | Audio del usuario (en paralelo con el STT) |
| Output principal | Emoción → LLM (como contexto) |
| Output secundario | Emoción → Avatar Controller (empatía visual) |
| Dataset | RAVDESS, CREMA-D, IEMOCAP |

---

### Módulos CV-A y CV-B — Computer Vision (opcionales)

| Módulo | Fuente | Uso |
|--------|--------|-----|
| CV-A | Cámara de hardware | El usuario pregunta algo visual con la cámara activa |
| CV-B | Cliente ligero en PC (red local) | El asistente comenta lo que el usuario hace en pantalla |

> Si la cámara está desactivada, el LLM responde que no puede ver — nunca inventa respuestas visuales.

---

## Tool Calling

El LLM puede invocar herramientas externas mediante un orquestador. **Los datos personales del usuario nunca salen del dispositivo** — solo salen las queries específicas de cada herramienta.

Herramientas previstas: búsqueda web · correo · recordatorios · calendario · APIs de terceros.

Cuando una herramienta está activa, el Avatar Controller recibe una señal para reflejarlo visualmente (lista animada, carrito, etc.).

---

## Stack tecnológico

| Capa | Opción principal | Alternativa |
|------|-----------------|-------------|
| LLM local | `ollama` / `llama.cpp` | LM Studio |
| Modelos LLM | Llama 3.1 8B / Mistral 7B (GGUF) | Modelos más pequeños para hardware final |
| STT | Whisper tiny/base (local) | Vosk |
| TTS | Kokoro (~80MB) | StyleTTS2 (~300MB, más expresivo) |
| Emoción en texto | DistilBERT + ONNX INT8 | BERT base |
| Emoción en voz | CNN + MFCCs / wav2vec2 | — |
| Lip sync | Visemas deterministas | Wav2Lip |
| Render 3D | Three.js / Godot | Unity |
| Tool calling | Custom / LangChain | LlamaIndex |

---

## Estructura del repositorio

```
/
├── docs/                        # Documentación completa del sistema
├── notebooks/                   # Experimentación y desarrollo
│   ├── 01_goemotions_data_pipeline.ipynb   # ✅ Completado
│   └── 02_distilbert_finetuning.ipynb      # 🔜 Próximo
├── src/                         # Código de producción
│   └── module_a/                # Módulo A — emotion detection
├── data/                        # Datasets y artefactos generados
│   ├── goemotions_all_splits.parquet
│   ├── train_collapsed.parquet
│   ├── collapse_schema.json
│   └── cooccurrence_pairs_ranked.csv
└── figures/                     # Gráficas para el paper científico
    └── fig01 → fig05            # .png + .pdf vectorial
```

---

## Reglas de colaboración

Ver sección 2 del documento de arquitectura para las reglas completas. Resumen:

1. **Este repo es la fuente de verdad** — si no está documentado, no existe oficialmente.
2. **Sin cambios silenciosos** — cualquier cambio que afecte interfaces o arquitectura se comunica antes de implementar.
3. **Interfaces definidas antes de codear** — inputs/outputs acordados por ambos antes de empezar.
4. **Hardware propone restricciones, software diseña dentro de ellas.**
5. **Notebooks en `/notebooks`, producción en `/src`** — nunca mezclar.
6. **No hardcodear** rutas, IPs ni credenciales — todo en config o variables de entorno.

---

*Documentación completa: `docs/Arquitectura_Asistente_Holografico.docx` — v1.2, Mayo 2026*
