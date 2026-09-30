# MONIKA — Módulo A · Contexto de trabajo

> Documento de trabajo para continuar el desarrollo del Módulo A en Claude Code.
> Resume el estado actual, la arquitectura, los problemas abiertos y los próximos pasos.

---

## 1. Contexto del proyecto

**MONIKA** es un asistente de voz con avatar holográfico que corre **100% local** en hardware modesto (sin GPU de alta gama para inferencia). Arquitectura modular estricta: cada componente tiene interfaces bien definidas y puede reemplazarse sin tocar los demás.

**Módulo A** detecta la emoción predominante en el **texto del usuario** (escrito o transcrito por el STT) y la distribuye a dos destinos:
1. **LLM**: como contexto del turno ("el usuario parece triste"), solo si `confidence ≥ 0.65` y no es `neutral`.
2. **Avatar Controller**: para que el avatar reaccione empáticamente mientras escucha.

> **Cambio de rol (2026-09-30).** Antes el Módulo A clasificaba el texto que *genera* el LLM y alimentaba al Avatar y al TTS. Ahora la emoción del asistente la emite el propio LLM con tags inline (`<joy> … <neutral> …`, repertorio en `config/emotions.json`), y el Módulo A pasó a clasificar al usuario. Detalle y razones: `README.md` §4.1 y §4.5. Las cifras de abajo siguen vigentes: el set manual ya está compuesto de relatos humanos en primera persona, el mismo tipo de texto que escribe un usuario.

Objetivo de latencia: P95 < 80 ms en CPU (se cumple con amplio margen).

---

## 2. Estado actual del modelo

- **Modelo base:** DistilBERT multilingüe (`distilbert-base-multilingual-cased`, 6 capas, EN + ES)
  — run activo `..._20260612_003247`. (XLM-RoBERTa fue el modelo anterior; sus
  exports quedan en `experiments/xlm_roberta/`.)
- **Dataset:** GoEmotions EN (58k) + GoEmotions ES traducido `mrm8488/go_emotions-es-mt` (54k) ≈ 112k ejemplos
- **Clases:** 10 (colapsadas empíricamente de las 28 de GoEmotions)
  `joy, love, admiration, optimism, curiosity, sadness, anger, disgust, fear, neutral`
- **Runtime:** ONNX Runtime INT8 (cuantización dinámica). CPU only — ORT 1.25.1 no soporta CUDA 13 del sistema.
- **F1-macro test set (GoEmotions):** 0.544
- **Validación sobre el set manual ampliado** (`data/eval_scenarios.json`, 60 escenarios =
  10 emociones × 2 idiomas × 3 longitudes, split dev 40 / test_final 20):
  **test_final 60.0%** (EN 60% / ES 60%), dev 70.0%, pooled 66.7%. Config shipped
  (`min_tokens=128, ema_alpha=0.40, sin logit_bias`). Reproducible con
  `~/.venvs/MONIKA/bin/python eval_active_model.py` → escribe
  `data/eval_results_<run>.json` y `figures/fig13_eval_active_model.png`.
  Mejores clases: `admiration`/`neutral` 100%, `sadness`/`fear` 83%; peor: `disgust` 33%
  (sink dominante de error = `sadness`). El barrido de hiperparámetros se hizo SOLO
  sobre dev y no justificó retunear (ganancia ≤ 1 escenario/40, ruido).
- **Costo de la cuantización (FP32 vs INT8, misma config):** en `test_final` ambos
  dan 60.0% (costo **0 pp**); en pooled FP32 68.3% vs INT8 66.7% (+1.6 pp, ruido).
  Acuerdo de predicciones FP32↔INT8: 90% test_final / 93% pooled. → INT8 se queda
  en producción. Figura `figures/fig14_eval_fp32_vs_int8.png`.
- **Latencia de inferencia (CPU, p50/p95, metodología NB03):** INT8 1.7/2.5 ms @16 tok
  → 5.2/6.0 ms @128 tok; FP32 6.9/8.2 → 15.6/16.9 ms (INT8 ~3.0–4.1× más rápido).
  End-to-end del detector (push→emit): INT8 p95 3.1 ms / FP32 p95 9.6 ms — ambos
  muy por debajo del objetivo de 80 ms.

### Esquema de colapso (28 → 10)
| Clase final | Clases GoEmotions |
|---|---|
| joy | joy, amusement, excitement |
| love | love, caring, gratitude |
| admiration | admiration, approval, **pride** |
| optimism | optimism, relief, desire |
| curiosity | curiosity, realization, **surprise**, confusion |
| sadness | sadness, grief, remorse, disappointment |
| anger | anger, annoyance, disapproval |
| disgust | disgust |
| fear | fear, nervousness, embarrassment |
| neutral | neutral |

> Nota: `pride` se colapsó en `admiration` (GoEmotions lo captura como orgullo admirativo, no arrogante; ~95 ejemplos, confusión sistemática). `surprise` se colapsó en `curiosity` (co-ocurrencia alta + ambigüedad en texto conversacional).

---

## 3. Configuración del EmotionDetector

```python
EmotionDetector(
    onnx_path        = 'onnx/emotion_detector_int8.onnx',
    tokenizer_path   = 'onnx/tokenizer',
    group_names      = GROUP_NAMES,   # 10 clases
    thresholds       = {},            # vacío — el threshold de disgust era artefacto del dataset
    logit_bias       = {},            # legado: personalidades del asistente (ya no aplica, ver §1)
    min_tokens       = 64,            # óptimo empírico (mejor balance latencia/calidad)
    confidence_floor = 0.65,
    ema_alpha        = 0.40,          # peso del chunk actual vs histórico acumulado
    use_gpu          = True,          # fallback automático a CPU
)
```

### Interfaz pública
- `classify(text: str) -> EmotionEvent` — **planeada** (README §4.1): un mensaje completo del usuario; equivale a `push(text)` + `flush()`
- `push(chunk: str)` — recibe texto en streaming, no bloqueante (útil para STT incremental o como fallback si el LLM no emite tags)
- `flush()` — fuerza clasificación al fin del texto; siempre emite
- `reset()` — limpia estado al inicio de turno
- `on_emotion(callback)` — registra destino del EmotionEvent
- `set_personality(thresholds, logit_bias)` — legado (personalidades del asistente)

### Contrato de salida
```python
EmotionEvent { emotion: str, confidence: float, timestamp_ms: float }
# contrato común planeado (README §4.5): + source: "user_text" | "user_voice" | "assistant_tag"
```

---

## 4. Mecanismos internos

### Buffer + disparo de inferencia
- El texto se acumula en `self._buffer` chunk por chunk.
- `_infer()` se dispara cuando hay **min_tokens NUEVOS** desde la última inferencia (no el total — esto se arregló recientemente, ver §5) Y o bien hay puntuación de quiebre (`.!?\n`) o se acumuló el doble de min_tokens.
- `_tokens_at_last_infer` marca cuántos tokens había tras la última clasificación.
- `_last_break_pos` trackea la posición del último FLUSH_CHAR para recortar el buffer.

### EMA sobre probabilidades
- En lugar de emitir la clase del chunk aislado, se acumula:
  `prob_ema = α·probs + (1-α)·prob_ema` con α=0.40
- Suaviza cambios bruscos de emoción entre chunks.
- Se resetea en `flush()` y `reset()`.

### Output Formatter
- Aplica thresholds por clase sobre el EMA. Si la clase ganadora no supera su umbral, toma la siguiente.
- Si ninguna supera el floor (`confidence_floor=0.65`) y no es `force`, no emite (retiene última emoción).
- Fallback: si ninguna clase supera su threshold, retiene la de mayor probabilidad (garantiza que flush siempre emite).

### Optimizaciones aplicadas
- Warmup de 3 inferencias dummy en `__init__`.
- `_last_break_pos` trackeado en push (O(len chunk)) en vez de rfind (O(len buffer)).
- `_logit_bias_indexed`: índices precalculados para evitar `group_names.index()` en cada infer.

---

## 5. RESUELTO — el buffer no se recortaba (H1 confirmada)

### Causa raíz
En `_infer()` el `return` por `confidence_floor` se ejecutaba **antes** del recorte del buffer:

```python
if conf < self.confidence_floor and not force:   # ← return prematuro
    return
# recorte (nunca se alcanzaba con confianza baja)
self._buffer = self._buffer[self._last_break_pos + 1:]
```

Como la mayoría de los chunks intermedios tienen confianza baja (<0.65), el método salía sin tocar el buffer ni `_last_break_pos`. En el siguiente `push()` el buffer seguía creciendo con todo el texto histórico. La firma del bug era inconfundible: el buffer **solo** se recortaba en los escenarios de confianza alta (curiosity, sadness, love) y nunca en los de confianza baja (joy, anger, fear...).

### Fix aplicado
Se invirtió el orden: **el buffer se recorta siempre** (consumir ≠ emitir). El `confidence_floor` solo decide si se dispara el `EmotionEvent`, no si avanza el buffer. Aplicado en `demo_emotion_detector.py` y en la celda 17 del Notebook 03. De paso se cambió `DistilBertTokenizerFast` → `AutoTokenizer` (consistencia con XLM-RoBERTa).

### Verificación
Test de historial regenerado con el código corregido (escenario "joy", chunk 64) — la columna `buffer` ahora **cambia** entre filas, prueba de que se recorta:
```
#  tok  chunk raw       tras EMA        emite  buffer
0  88   curiosity 0.39  curiosity 0.39  no     "Hoy fue uno de esos días que uno quisiera guarda..."
1  70   joy 0.54        curiosity 0.26  no     "Sentí una ligereza en el pecho que casi me hacía..."
```

> El test de historial y el barrido de alpha quedaron como celdas permanentes en el Notebook 03 (antes del resumen). Genera además `figures/fig12_alpha_sweep.{png,pdf}`.

### Pendiente real: accuracy (H2/H3 siguen abiertas)
El fix arregló recorte, latencia y EMA — **no** la precisión. La accuracy (~57%) sigue limitada por el dominio: textos narrativos largos vs. comentarios cortos de Reddit de GoEmotions. H2 (`max_length=128` trunca) y H3 (mismatch de dominio) siguen siendo las hipótesis a atacar para mejorar calidad.

---

## 6. Métricas de latencia (DESPUÉS del fix del buffer)

| Chunk | P50 antes | P50 ahora | P95 ahora | Aciertos |
|---|---|---|---|---|
| 32 | 119ms | 72ms | 82ms | 12/20 |
| 64 | 70ms | 42ms | 47ms | 12/20 |
| 128 | 56ms | 31ms | 33ms | 10/20 |

> El fix del buffer **bajó la latencia ~40%** (confirma que el buffer sin recortar era el cuello de botella real, no un empeoramiento como se creía antes). Chunk 64 sigue siendo el óptimo: misma accuracy que 32 con la mitad de latencia. Benchmark INT8 puro (cell 13) y e2e (cell 27): P95 < 20ms.

### Barrido de alpha del EMA
Con `confidence_floor=0.0` (calidad pura), promedio sobre chunks 32/64/128:

| alpha | Promedio | | alpha | Promedio |
|---|---|---|---|---|
| 0.15–0.30 | ~48–50% | | 0.60 | 51.7% |
| **0.40** | **56.7%** ← óptimo | | 0.80–1.00 | ~48% |
| 0.50 | 53.3% | | | |

> **`alpha=0.40` (el valor actual del código) es el óptimo global.** El EMA aporta ~8 puntos sobre no tener memoria (`alpha=1.0` → 48.3%). Con solo 20 escenarios hay ruido (cada acierto = 5%), pero la tendencia —pico en 0.40–0.60, caída en los extremos— es consistente.

---

## 7. Estado y próximos pasos

**Hecho esta sesión:**
1. ✅ **§5 resuelto** — buffer se recorta (consumir ≠ emitir). Verificado con test de historial.
2. ✅ **Latencia mejorada ~40%** — el recorte era el cuello de botella real.
3. ✅ **Alpha del EMA confirmado** — 0.40 es el óptimo (barrido sobre 20 escenarios).
4. ✅ Tests de historial y barrido de alpha como celdas permanentes en Notebook 03.
5. ✅ Notebook 03 robustecido: `RUN_NAME` explícito, `AutoTokenizer/AutoModel`, `source_run` en `detector_config.json`.

**Pendiente — mejorar accuracy (H2/H3):**
- ¿Subir `max_length`? (impacta latencia) — H2. Pierde prioridad: los mensajes de usuario suelen ser cortos.
- ¿Estrategia de ventana deslizante en vez de buffer creciente? Pierde prioridad por la misma razón (`classify()` es de un solo mensaje).
- H3 (dominio): ~~fine-tuning sobre texto generado por LLM~~ ya no aplica tras el cambio de rol. Ahora el dominio objetivo es el mensaje conversacional corto dirigido a un asistente y la transcripción de STT (sin puntuación). Conviene ampliar el set manual con esos casos antes de tocar el modelo.

**Pendiente — nuevo rol:**
- Implementar `classify(text)` y el campo `source` en `EmotionEvent`.
- Extraer `EmotionDetector` de `demo_emotion_detector.py` a `src/` (regla de arquitectura).

---

## 8. Herramientas de diagnóstico disponibles

### Test de historial de inferencias
Instrumenta `_infer()` para capturar cada inferencia interna: tokens en buffer, emoción cruda del chunk, emoción tras EMA, si emitió, y el texto procesado. Permite ver el razonamiento completo paso a paso en lugar de tratar el detector como caja negra.

### Test de chunk size
Compara chunk sizes [32, 64, 128] midiendo latencia (P50/P95/P99) y accuracy contra emociones esperadas explícitas. Incluye distribución de predicciones, errores por clase, classification report y confusion matrix.

### Escenarios de evaluación
`data/eval_scenarios.json` — **60 escenarios** (10 emociones × 2 idiomas × 3 longitudes),
con emoción esperada conocida y split `dev` (40, para iterar/tunear) / `test_final`
(20, medición única final). Sustituye al set legacy de 20 escenarios. El script
`eval_active_model.py` lo evalúa de punta a punta respetando la disciplina de splits.
Clases: `joy, love, admiration, optimism, curiosity, sadness, anger, disgust, fear, neutral`.

---

## 9. Artefactos del módulo

```
onnx/
├── emotion_detector_int8.onnx   # modelo de producción
├── fp32/model.onnx              # referencia de calidad
├── tokenizer/                   # tokenizador DistilBERT multilingüe
└── detector_config.json         # config completa

data/
├── train_collapsed.parquet      # EN+ES, 10 clases
├── val_collapsed.parquet
├── test_collapsed.parquet
└── collapse_schema.json         # mapa 28→10

models/{run_name}/               # checkpoints HuggingFace
demo_emotion_detector.py         # clase EmotionDetector + demo interactiva (personalidades = legado)
eval_active_model.py             # validación del modelo activo sobre eval_scenarios.json
```

### Notebooks
- `01_goemotions_data_pipeline.ipynb` — descarga, análisis, colapso, combinación EN+ES
- `02_*_finetuning.ipynb` — fine-tuning DistilBERT multilingüe (variantes XLM-RoBERTa/EN en `experiments/`), evaluación, calibración
- `03_onnx_export_and_inference.ipynb` — export ONNX, benchmark, EmotionDetector

---

## 10. Stack técnico (versiones validadas)

```
optimum==2.0.0
transformers==4.55.4
tokenizers==0.21.4
onnxruntime-gpu==1.25.1   # CPU only — no soporta CUDA 13
torch==2.11.0+cu130       # GPU sí, para entrenamiento
Python 3.14
```

Entrenamiento: RTX 4060 Ti. Inferencia: CPU.