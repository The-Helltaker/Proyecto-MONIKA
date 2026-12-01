

// PROYECTO:

**ASISTENTE CON AVATAR HOLOGRÁFICO**

DOCUMENTO DE ARQUITECTURA Y DISEÑO DEL SISTEMA

Versión 1.5  ·  Octubre 2026 (v1.0 Abril 2026)

**\[ PRIVADO — USO PERSONAL \]**

**ACCESS GRANTED**

# **// ÍNDICE**

**1\.** Visión General del Proyecto	3

  1.1 Principios de diseño	3

  1.2 Fases del proyecto	3

**2\.** Fundamentos y Reglas de Trabajo Colaborativo	4

  2.1 División de responsabilidades	4

  2.2 Reglas de arquitectura	4

  2.3 Reglas de código	5

  2.4 Reglas de comunicación y flujo de trabajo	5

**3\.** Arquitectura del Sistema	6

  3.1 Descripción del flujo principal	6

  3.2 Consideraciones de rendimiento	7

**4\.** Módulos del Sistema	8

  4.1 Módulo A — Detección de emociones en texto del usuario	8

  4.2 Módulo B — Lip Sync	9

  4.3 Módulo C — Detección de emociones en voz	9

  4.4 Módulos CV-A y CV-B — Computer Vision (opcionales)	10

  4.5 Emoción del asistente — Tags inline del LLM

  4.6 LLM local dentro del proceso

  4.7 Entrada multimodal nativa del LLM (voz, imagen, video)

**5\.** Tool Calling y Herramientas Externas	11

**6\.** Avatar, Modelo 3D y Personalización	12

**7\.** Análisis Competitivo	13

**8\.** Stack Tecnológico Preliminar	14

**9\.** Decisiones Pendientes y Próximos Pasos	15

# **// 1\. VISIÓN GENERAL DEL PROYECTO**

Asistente de voz con avatar holográfico que corre completamente de forma local en el dispositivo del usuario. El proyecto evoluciona en fases: desde una implementación de software hasta un producto de hardware independiente.

La meta final es un dispositivo físico autónomo con micrófono, pantalla holográfica, cámara opcional y capacidad de conectarse a internet únicamente para herramientas externas específicas — nunca para enviar datos personales a servidores en la nube.

## **\> 1.1 Principios de diseño**

**RULE:** Toda decisión de arquitectura e implementación se justifica por los **tres pilares**, en este orden: **(1) seguridad de los datos del usuario, (2) velocidad, (3) calidad de respuesta.** Las afirmaciones de latencia se respaldan con mediciones, no con supuestos.

▸ Privacidad total: los datos del usuario nunca salen del dispositivo local.

▸ Modularidad: cada componente es independiente y reemplazable.

▸ Computer Vision opcional: la arquitectura base funciona sin cámara; los módulos de visión se conectan sin modificar el núcleo.

▸ Optimización para hardware modesto: debe correr en equipos de consumo realistas, sin GPU de alta gama.

▸ Procesamiento en streaming: los módulos procesan por chunks para minimizar latencia percibida.

## **\> 1.2 Fases del proyecto**

▸ **Implementación y validación de módulos de IA en entorno virtual.**Fase 1 — Software (actual):

▸ **Integración en dispositivo físico con hologramas, micrófono y cámara.**Fase 2 — Prototipo hardware:

▸ **Versión comercial con marketplace de modelos, voces y personalidades.**Fase 3 — Producto:

# **// 2\. FUNDAMENTOS Y REGLAS DE TRABAJO COLABORATIVO**

Este documento es la fuente de verdad del proyecto. Antes de tocar cualquier parte del sistema — código, hardware o arquitectura — se deben leer y respetar las reglas de esta sección. El objetivo es evitar duplicación de esfuerzos, conflictos de diseño y trabajo perdido.

## **\> 2.1 División de responsabilidades**

| Área | Responsable principal | Puede colaborar | Notas |
| :---- | :---- | :---- | :---- |
| Arquitectura de IA / módulos | Dev (tú) | Hardware lead con previa consulta | Cambios de arquitectura requieren consenso |
| Código de módulos de IA | Dev (tú) | Hardware lead en partes no-críticas | Ver reglas de código |
| Hardware físico / circuitos | Hardware lead | Dev solo en definición de interfaces |  |
| Protocolo de comunicación entre módulos | Dev (tú) | Hardware lead debe conocerlo | Definir juntos, implementar separado |
| Modelo 3D / animaciones | Dev (tú) | Hardware lead puede proponer assets |  |
| Integración HW \+ SW | Ambos | — | Trabajo conjunto obligatorio |
| Documentación técnica | Dev (tú) | Hardware lead agrega notas de HW | Este documento |

## **\> 2.2 Reglas de arquitectura**

**RULE:** Nunca modificar la arquitectura base sin documentarlo primero en este archivo y discutirlo con el otro integrante.

**RULE:** Cada módulo debe tener inputs y outputs claramente definidos ANTES de implementarse. No se empieza a codear sin una definición de interfaz aprobada.

**RULE:** Los módulos opcionales (CV-A, CV-B) deben conectarse sin modificar módulos existentes. Si requieren cambios en otro módulo, se documenta y se discute primero.

**RULE:** El sistema base (sin CV) debe funcionar en todo momento. No se rompe el core para implementar features opcionales.

**RULE:** Las decisiones de arquitectura se documentan aquí con fecha y razón. No se toman decisiones de diseño importantes de forma verbal sin registrarlas.

## **\> 2.3 Reglas de código**

**RULE:** Todo el código vive en el repositorio compartido. Nada de código en archivos locales sin pushear.

**RULE:** Cada módulo vive en su propio directorio con su propio README que describe: qué hace, qué recibe, qué retorna y cómo ejecutarlo.

**RULE:** No se hace merge a main sin que el otro integrante haya revisado el PR, excepto en fixes críticos.

**RULE:** Los notebooks de experimentación van en /notebooks. El código de producción va en /src. Nunca mezclar.

**RULE:** No se hardcodean rutas, IPs ni credenciales. Todo en archivos de configuración o variables de entorno.

**RULE:** Si se cambia la interfaz de un módulo (inputs u outputs), se actualiza primero este documento y se avisa al otro integrante antes de hacer el cambio.

## **\> 2.4 Reglas de comunicación y flujo de trabajo**

**RULE:** Cualquier cambio que afecte al otro integrante (interfaz de módulo, protocolo, specs de hardware) se comunica ANTES de implementar, no después.

**RULE:** Si hay una decisión técnica importante pendiente, se deja marcada en la sección 9 (Pendientes) de este documento hasta resolverse.

**RULE:** El hardware lead consulta al dev antes de definir cualquier spec de hardware que afecte los módulos de IA (latencia, memoria disponible, puertos, etc.).

**RULE:** El dev consulta al hardware lead antes de asumir capacidades de hardware (velocidad de procesamiento, conectividad, sensores disponibles).

**NOTE:** *Este no es un documento estático. Si algo de lo que está aquí ya no aplica o cambió, se actualiza. Un documento desactualizado es peor que no tener documento.*

# **// 3\. ARQUITECTURA DEL SISTEMA**

El sistema se compone de capas bien definidas que procesan la entrada del usuario, generan una respuesta inteligente y controlan el estado visual del avatar en tiempo real.

**NOTE:** *Diagrama de arquitectura: insertar imagen exportada del diagrama SVG aquí. (Ver diagrama en el chat de diseño)*

**NOTE:** *Diagramas vigentes (2026-09-30): Documentacion/arquitectura\_sistema\_asistente\_avatar\_v6.svg (sistema completo) y Documentacion/module\_a\_user\_emotion.svg (Módulo A). Documento Word vigente: Documentacion/Arquitectura\_Asistente\_Holografico\_v5.docx (generado desde este README). Los diagramas v5, module\_a\_updated\_dual\_output.svg y el .docx v4 son anteriores al cambio de rol del Módulo A y se conservan solo como histórico. Los diagramas v6 y el .docx v5 son anteriores a la decisión de entrada multimodal nativa (4.7, 2026-10-01): todavía muestran STT y Módulo C.*

## **\> 3.1 Descripción del flujo principal**

El flujo base (sin módulos opcionales de Computer Vision) opera así:

▸ El usuario habla o escribe al asistente.

▸ Si habla, un detector de actividad de voz (VAD) corta su turno y el audio entra **directo al LLM**, sin pasar a texto (sección 4.7). Ya no hay módulo Speech to Text ni Módulo C en el flujo base.

▸ Si escribe, el texto va directo al LLM. Desde el 2026-10-16 no hay un clasificador aparte para la emoción del usuario: la percibe el propio LLM, en texto y en voz (4.1, 4.5).

▸ El LLM recibe el mensaje del usuario (texto o audio, y opcionalmente una imagen) y genera una respuesta. La respuesta lleva tags de su propia emoción inline, que ya reflejan lo que percibe en el usuario (`<joy> Texto… <neutral> Texto…`) tomados del repertorio configurado (ver sección 4.5).

▸ Si la respuesta requiere una herramienta externa, el Orquestador gestiona la llamada y devuelve el resultado al LLM.

▸ El Emotion Tag Parser extrae los tags del stream del LLM, entrega el texto limpio por segmentos al TTS Engine (cada segmento con su tono de voz) y emite al Avatar Controller un EmotionEvent por cada cambio de emoción del asistente.

▸ El módulo Text to Speech convierte cada segmento a voz con la emoción correspondiente; el Módulo B sincroniza el movimiento labial con el audio.

▸ El Avatar Controller recibe señales del Emotion Tag Parser (emoción del asistente y del usuario, esta para reacciones empáticas) y del Módulo B (visemas), y orquesta el estado visual del modelo 3D.

▸ El motor de render muestra el avatar con las animaciones, expresiones y gestos correspondientes.

## **\> 3.2 Consideraciones de rendimiento**

El sistema completo debe correr localmente en hardware de consumo. Estrategias para mantener latencia aceptable:

▸ **El LLM empieza a hablar antes de terminar de generar toda la respuesta.**Streaming por chunks:

▸ **El LLM emite el tag de emoción como primer token de cada segmento, así que la emoción se conoce antes de que exista el texto a sintetizar, sin costo de inferencia adicional.**Emoción anticipada:

▸ **Usar visemas deterministas mapeados a fonemas en lugar de un modelo pesado frame a frame.**Lip sync ligero:

▸ **Los módulos de visión se activan al recibir una pregunta visual, no en video continuo.**CV bajo demanda:

▸ **La voz entra directo al LLM: no hay una etapa de transcripción en serie antes de generar (4.7).**Sin STT:

▸ **Modelos GGUF cuantizados cargados en el mismo proceso con llama.cpp (llama-cpp-python, backend Vulkan), sin servidor ni puertos (4.6).**LLM cuantizado:

# **// 4\. MÓDULOS DEL SISTEMA**

## **\> 4.1 Módulo A — Detección de emociones en texto del usuario**

**ℹ**  *Módulo principal para el proyecto de clase.*

**DECISIÓN (2026-10-16) — El Módulo A sale del flujo en ejecución.** La emoción del usuario la percibe el propio LLM y la refleja en su respuesta (4.5). Del 2026-10-16 al 2026-10-17 la declaraba con un tag `<user:emoción>`; se quitó porque ningún módulo lo usaba (4.5). El modelo entrenado, su evaluación y el paper se conservan como trabajo del proyecto de clase; el código sigue en Modulo A/, pero MONIKA ya no lo carga.

*Razón, medida en evals/user\_emotion/ (2026-10-16, Gemma 4 E4B, mismos 60 escenarios y 10 clases del set manual):*

| Método | test\_final (20) | dev (40) | pooled (60) | EN / ES | Latencia |
| :---- | :---- | :---- | :---- | :---- | :---- |
| Módulo A (DistilBERT INT8, protocolo de eval\_active\_model.py) | 65% | 70% | 68% | 73% / 63% | 9 ms CPU |
| LLM como clasificador (prompt dedicado, temperatura 0\) | 100% | 100% | 100% | 100% / 100% | 90 ms |
| **LLM con `<user:…>` dentro de su respuesta normal (temperatura 0.7, 3 corridas)** | **90% (85–95%)** | **93%** | **92%** | **90% / 93%** | \+45 ms de TTFT |

◆  **Calidad:** el LLM acierta 92% contra 68%, y cubre también la voz (4.7), donde el Módulo A no tiene texto que clasificar. Con el tag, el formato fue válido en el 100% de las respuestas y los tags del asistente no se afectaron (100% empiezan con un tag válido). Errores restantes, entre clases vecinas: fear → sadness (8 de 15), admiration → love, optimism → joy.

◆  **Velocidad:** el tag agrega unos pocos tokens antes de la respuesta: TTFT p50 \~104 ms contra \~59 ms. Se compensa con un modelo menos que cargar y ejecutar. (El tag se quitó el 2026-10-17, 4.5.)

◆  **Seguridad de los datos:** sin cambio; todo sigue en el mismo proceso.

◆  **Límite de la medición:** el 100% del clasificador indica que el set es fácil para un LLM (relatos explícitos en primera persona). Faltan mensajes cortos y ambiguos y voz real.

◆  Con el mismo protocolo, el Módulo A dio 65% en test\_final contra el 60.0% publicado (1 escenario). Lo más probable es la versión de onnxruntime del entorno recreado; no se confirmó para no sobrescribir las latencias del paper. Las cifras del paper no cambian.

◆  Bug conocido, no corregido porque el módulo sale del flujo: `classify()` devuelve None con textos de ≥128 tokens que terminan en puntuación si la inferencia intermedia queda bajo el confidence\_floor (consume el buffer sin emitir).

Lo que sigue en esta sección describe el módulo como quedó para el proyecto de clase.

**DECISIÓN (2026-09-30) — Cambio de rol del Módulo A.** El Módulo A deja de clasificar el texto generado por el LLM y pasa a clasificar el **texto del usuario**.

*Razón:* la emoción del asistente la conoce mejor el propio LLM, que la emite como tags inline (sección 4.5). Así sale antes (primer token del segmento, en vez de esperar \~128 tokens), permite cambiar de emoción dentro de un mismo mensaje y se amplía el repertorio sin reentrenar. Tampoco hay distribution shift, porque el LLM entiende su propio contexto y personalidad.

En cambio, la emoción del usuario no la da el LLM gratis. Para eso un clasificador rápido y separado sí aporta, y GoEmotions (texto humano de Reddit) se parece mucho más a lo que escribe un usuario que a lo que genera un asistente. El modelo entrenado, la evaluación y el paper se conservan; solo cambia su lugar en el pipeline.

| MÓDULO | A — Detección de emociones en texto del usuario |
| :---- | :---- |
| **Tipo de problema** | Clasificación |
| **Input** | Texto escrito del usuario (mensaje completo). Con entrada por voz no hay transcripción: ver 4.7 |
| **Output** | EmotionEvent {"emotion": str, "confidence": float, "timestamp_ms": float, "source": "user_text"} |
| **Destinos del output** | Fuera del flujo desde 2026-10-16. Antes: LLM (contexto de sistema: 'El usuario parece frustrado') \+ Avatar Controller (reacción empática) |
| **Dataset** | GoEmotions — Google Research (Demszky et al., ACL 2020\) \+ traducción ES (mrm8488/go\_emotions-es-mt) |
| **Modelo base** | distilbert-base-multilingual-cased fine-tuneado \+ ONNX Runtime INT8 |
| **Clases** | 10 (colapsadas desde las 28 originales de GoEmotions) |
| **Prioridad** | Alta — módulo principal del proyecto de clase |

**— Interfaz del módulo**

Entrada:

◆  detector.classify(text: str) \-\> EmotionEvent — clasifica un mensaje completo del usuario (bloqueante, \~2–6 ms en CPU INT8). Equivale a push(text) \+ flush(). Implementado (2026-10-01) en Modulo A/demo\_emotion\_detector.py; el EmotionEvent ya incluye source.

◆  detector.push(chunk: str) / detector.flush() — se conservan para texto en streaming (p. ej. un STT incremental); flush() siempre emite.

Salida: EmotionEvent con el contrato común de la sección 4.5, con source = "user_text".

**— Inyección al LLM (histórico)**

*Obsoleto desde 2026-10-16: el LLM percibe la emoción del usuario por sí mismo.* La emoción del usuario se agregaba como contexto del turno, por ejemplo `[emoción del usuario: sadness (0.81)]`, solo si confidence ≥ confidence\_floor (0.65, el mismo umbral que ya usa el detector). Por debajo del umbral, o con neutral, no se inyecta nada, para no sesgar al LLM con predicciones dudosas. El LLM la toma como una pista, no como un hecho: el modelo acierta \~60–67% en el set manual (ver Estado actual).

**— Estado actual (2026-09-30)**

◆  Modelo activo: distilbert-base-multilingual-cased, run 20260612\_003247 — test F1-macro 0.544 (GoEmotions EN+ES).

◆  Validación manual end-to-end (60 escenarios, EN+ES): test\_final 60.0%, pooled 66.7%. Latencia INT8 e2e p95 3.1 ms.

◆  Los escenarios del set manual son relatos en primera persona escritos por humanos ("We won! I'm jumping around…"), es decir, el mismo tipo de texto que escribe un usuario. La validación ya mide el nuevo rol. Queda sin cubrir el estilo conversacional corto dirigido a un asistente ("ya no sé qué hacer con esto") y las transcripciones del STT (pendiente, sección 9).

**— Fusión con el Módulo C**

*En pausa desde 2026-10-01: el Módulo C podría no implementarse si el LLM percibe la emoción directamente del audio (4.7).* Si se implementa, cuando ambos estén disponibles, el Módulo A (qué dice el usuario) y el Módulo C (cómo lo dice) se combinan antes de inyectarse al LLM. Por ejemplo, "está bien" con voz tensa → la emoción de voz tiene prioridad. La regla de fusión queda pendiente (sección 9) hasta que exista el Módulo C.

**— Estrategia de timing con el TTS (histórico)**

*Obsoleto desde el cambio de rol del 2026-09-30.* El tono del TTS ahora viene de los tags del LLM (sección 4.5). Se conservan abajo los candidatos de TTS evaluados.

TTS candidatos evaluados:

◆  Kokoro — primera opción (\~80MB, baja latencia, muy liviano)

◆  StyleTTS2 — segunda opción (más expresivo, control de style vector, \~300MB)

◆  Coqui TTS — tercera opción (menos mantenida actualmente)

◆  Bark — descartado (muy expresivo pero demasiado lento para tiempo real)

**— Consideración de personalidad y distribution shift**

El asistente puede tener personalidades excéntricas definidas por el usuario (orgulloso, irritable, muy cariñoso, etc.). Esto introduce distribution shift respecto al dataset de entrenamiento (GoEmotions, distribución neutral de Reddit). La solución adoptada es temperature scaling por personalidad: ajuste de logits antes del softmax según un prior de clase configurable por perfil, sin necesidad de re-entrenar el modelo.

*Nota (2026-09-30):* con el cambio de rol, el Módulo A ya no clasifica texto del asistente, así que este problema desaparece: la personalidad se expresa directamente en los tags del LLM. set\_personality() se conserva en el código, pero ya no es necesario en el pipeline.

**— Stack técnico**

| COMPONENTE | DECISIÓN Y JUSTIFICACIÓN |
| :---- | :---- |
| **Modelo base** | distilbert-base-multilingual-cased fine-tuneado (6 capas). DistilBERT retiene \~97% del performance de BERT con 40% menos parámetros y \~60% menos latencia; la variante multilingüe cubre EN+ES |
| **Runtime** | ONNX Runtime local con cuantización INT8 para hardware modesto |
| **Dataset** | GoEmotions (Google Research, Demszky et al., ACL 2020\) — 58,000 comentarios de Reddit, 28 emociones multi-label \+ traducción automática ES (mrm8488/go\_emotions-es-mt) |
| **Descarga** | google-research-datasets/go\_emotions vía HuggingFace Datasets (fuente canónica, splits reproducibles) |
| **Clases finales** | 10 (colapsadas desde 28 en dos pasos: 28 → 12 → 10; criterio: co-ocurrencia empírica \+ inspección cualitativa \+ confusión del primer entrenamiento) |

**— Esquema de colapso de clases (28 → 12\), versión inicial; el esquema vigente de 10 clases está en "Cambios al esquema de clases"**

El colapso emerge de evidencia empírica (co-ocurrencia \+ inspección cualitativa), no de decisión editorial a priori. Ratio de desbalance original: \~70:1 (neutral vs. embarrassment).

| CLASE FINAL | CLASES GoEmotions INCLUIDAS | NOTAS |
| :---- | :---- | :---- |
| joy | joy, amusement, excitement |  |
| love | love, caring, gratitude |  |
| admiration | admiration, approval |  |
| pride | pride | Clase independiente — frecuente en personalidades excéntricas |
| optimism | optimism, relief, desire |  |
| curiosity | curiosity, realization |  |
| surprise | surprise, confusion |  |
| sadness | sadness, grief, remorse, disappointment |  |
| anger | anger, annoyance, disapproval |  |
| disgust | disgust |  |
| fear | fear, nervousness, embarrassment |  |
| neutral | neutral |  |

**— Pipeline de datos — Notebook 01**

El notebook 01\_goemotions\_data\_pipeline.ipynb es el artefacto reproducible de esta etapa. Todas las semillas fijadas en SEED \= 42\. Ejecutar celdas en orden.

Lo que hace el notebook:

◆  Descarga GoEmotions en dos versiones: simplified (una etiqueta, para entrenamiento) y raw (multi-label binaria, para análisis de co-ocurrencia).

◆  Nota: trust\_remote\_code eliminado (obsoleto desde datasets \>= 2.19, GoEmotions migró a Parquet nativo). Logs de HuggingFace silenciados a nivel ERROR.

◆  Análisis de distribución — genera Figuras 1, 2 y 3 (PNG \+ PDF vectorial para el paper): distribución de 28 clases con zona crítica, distribución por split, longitud de texto por clase.

◆  Análisis de co-ocurrencia sobre versión raw: la versión raw NO tiene campo labels — índices activos se reconstruyen filtrando columnas con valor 1\. Output: cooccurrence\_pairs\_ranked.csv.

◆  Inspección cualitativa: 3 ejemplos reales por clase para validar que el colapso tiene sentido semántico, no solo estadístico.

◆  Aplicación del esquema de colapso 28 → 12 clases y generación de todos los artefactos.

Artefactos generados:

◆  data/goemotions\_all\_splits.parquet — dataset completo sin modificar

◆  data/train\_collapsed.parquet, val\_collapsed.parquet, test\_collapsed.parquet

◆  data/collapse\_schema.json — mapa completo de colapso (versionado, reproducible)

◆  data/cooccurrence\_matrix.parquet, cooccurrence\_normalized.parquet, cooccurrence\_pairs\_ranked.csv

◆  figures/fig01 → fig05 en formatos .png y .pdf vectorial para el paper

**ℹ**  *Siguiente paso: Notebook 02 — fine-tuning de DistilBERT con el esquema de 12 clases, class weights para compensar el desbalance residual, evaluación con F1-macro, confusion matrix y curvas de calibración.*

**— Pipeline de entrenamiento — Notebook 02**

El notebook 02\_distilbert\_finetuning.ipynb cubre fine-tuning completo, evaluación, calibración de threshold y generación de figuras para el paper. Prerequisito: Notebook 01 ejecutado y artefactos en data/ existentes.

**— Cambios al esquema de clases: 12 → 10 clases**

Antes de entrenar, el esquema fue revisado y reducido a 10 clases basándose en evidencia empírica del primer entrenamiento:

**◆  pride \+ admiration → admiration:** pride obtuvo F1 de 0.364 — la peor clase. El 38% de los casos reales de pride se predecían como admiration. Análisis cualitativo confirmó que pride en GoEmotions captura orgullo admirativo, semánticamente indistinguible de admiration. No existe dataset NLP con orgullo egocéntrico/arrogante como clase etiquetada (ausente en Ekman, Plutchik y Shaver). Clase nombrada admiration por honestidad semántica con lo que el modelo realmente aprendió.

**◆  curiosity \+ surprise → curiosity:** La confusion matrix mostró P(curiosity|surprise) \= 0.22 y P(surprise|curiosity) \= 0.11. En texto generado por un LLM conversacional ambas son difíciles de distinguir. Los pares anger/disgust (P \= 0.14 y 0.12) fueron evaluados y descartados — confusión insuficiente para justificar colapso.

Esquema final: joy · love · admiration · optimism · curiosity · sadness · anger · disgust · fear · neutral

**— Configuración del entrenamiento**

**ℹ**  *El notebook implementa SMOKE\_TEST \= True/False. Con True usa 256 ejemplos de train y 64 de val para verificar el pipeline antes del entrenamiento completo.*

| PARÁMETRO | VALOR | JUSTIFICACIÓN |
| :---- | :---- | :---- |
| Modelo base | distilbert-base-uncased | 40% menos params que BERT-base, \~97% del performance |
| Batch size | 32 | Óptimo para RTX 4060 Ti 16GB |
| Epochs | 8 | Early stopping decide el punto real |
| Learning rate | 1e-5 | Más conservador que 2e-5 inicial — reduce sobreajuste |
| Warmup ratio | 0.15 | Warmup más largo para lr más bajo |
| Weight decay | 0.02 | Regularización L2 aumentada respecto a iteración anterior |
| Grad clip | 1.0 | Estándar para transformers |
| Early stopping patience | 4 | Monitoreando f1\_macro |
| Desbalance de clases | compute\_class\_weight=balanced | Pesos pasados como weight a nn.CrossEntropyLoss |
| Hardware | NVIDIA RTX 4060 Ti | \~20–40 min para 8 épocas completas |

**ℹ**  *El primer entrenamiento con lr=2e-5 mostró sobreajuste a partir de la época 3\. Se redujo a 1e-5 y se aumentó weight\_decay a 0.02. El mejor checkpoint emergió en la época 3\.*

**— Resultados finales — Test set**

**ℹ**  *Histórico: esta tabla corresponde al baseline solo inglés (distilbert-base-uncased, F1-macro 0.56 sobre test EN). El modelo activo es el multilingüe EN+ES (F1-macro 0.544 sobre test EN+ES, n=10,824); ver "Estado actual" arriba y Modulo A/main.tex.*

Mejor checkpoint: época 3\. Resultados incluyen el threshold calibrado para disgust.

| CLASE | PRECISION | RECALL | F1 | SUPPORT |
| :---- | :---- | :---- | :---- | :---- |
| joy | 0.58 | 0.73 | 0.65 | 528 |
| love | 0.72 | 0.73 | 0.72 | 725 |
| admiration | 0.60 | 0.55 | 0.57 | 871 |
| optimism | 0.43 | 0.61 | 0.50 | 280 |
| curiosity | 0.53 | 0.60 | 0.56 | 723 |
| sadness | 0.47 | 0.64 | 0.54 | 369 |
| anger | 0.49 | 0.57 | 0.53 | 785 |
| disgust | 0.47 | 0.53 | 0.50 | 123 |
| fear | 0.46 | 0.68 | 0.55 | 138 |
| neutral | 0.68 | 0.43 | 0.52 | 1787 |
| macro avg | 0.54 | 0.61 | 0.56 | 6329 |

**ℹ**  *Contexto para el paper: GoEmotions original reporta F1 promedio de 0.46 con BERT-base sobre su taxonomía completa. Este sistema alcanza 0.56 con DistilBERT sobre 10 clases colapsadas empíricamente.*

**ℹ**  *Nota sobre neutral: recall bajo (0.43) — comportamiento aceptable y deliberado: un asistente con personalidad excéntrica debe emitir neutral con menor frecuencia que su distribución en Reddit.* *(Razonamiento previo al cambio de rol. Clasificando al usuario, un neutral bajo significa que se inyectan más emociones dudosas al LLM; el confidence\_floor de la inyección lo mitiga.)*

**— Calibración de threshold para disgust**

Sin threshold, disgust tenía precision 0.32 y recall 0.65 — el modelo la sobrepredicaba (247 predicciones para 123 casos reales). Falsos positivos: 67 casos de anger y 41 de neutral predichos como disgust.

Distribución de probabilidades en verdaderos positivos vs falsos positivos:

◆  Verdaderos positivos: media 0.783, p25 0.722

◆  Falsos positivos: media 0.620, p25 0.449

| THRESHOLD | PRECISION | RECALL | F1 |
| :---- | :---- | :---- | :---- |
| Sin threshold | 0.32 | 0.65 | 0.43 |
| 0.84 (máx F1) | 0.59 | 0.36 | 0.44 |
| 0.68 (elegido) ✓ | 0.47 | 0.53 | 0.50 |

**ℹ**  *Decisión de arquitectura: el threshold NO vive en el modelo sino en el Output Formatter del Módulo A. El modelo devuelve probabilidades crudas y el formatter aplica thresholds por clase antes de emitir el EmotionEvent. Permite configurar thresholds sin reentrenar.* *(Estado actual: el modelo activo multilingüe se exporta con thresholds = {} en onnx/detector\_config.json. El threshold de disgust era un artefacto del baseline inglés y no se aplica en producción. Los thresholds "por personalidad" dejaron de tener sentido con el cambio de rol del 2026-09-30. El mecanismo del Output Formatter se conserva por si hace falta.)*

THRESHOLDS \= {'disgust': 0.68}

\# El resto de clases usa argmax estándar (threshold implícito de 0.5)

**— Artefactos generados**

◆  models/{run\_name}/best\_model/ — checkpoint del mejor epoch en formato HuggingFace

◆  models/{run\_name}/history.json — curvas de loss y F1 por época

◆  models/{run\_name}/test\_results.json — métricas completas en formato estructurado

◆  models/{run\_name}/classification\_report.txt — reporte sin threshold (baseline)

◆  models/{run\_name}/classification\_report\_thresholded.txt — reporte final calibrado

◆  figures/fig06\_training\_curves.{png,pdf} — curvas de entrenamiento

◆  figures/fig07\_f1\_per\_class.{png,pdf} — F1 por clase en test set

◆  figures/fig08\_confusion\_matrix.{png,pdf} — confusion matrix normalizada

**ℹ**  *Notebook 03 (hecho): exportación a ONNX FP32 → INT8, benchmark de latencia en CPU y EmotionDetector con interfaz push/flush \+ EmotionEvent bus y threshold integrado en el Output Formatter. La validación end-to-end está en eval\_active\_model.py.*

## **\> 4.2 Módulo B — Lip Sync**

**NOTE:** *Segunda opción para el proyecto de clase. Requiere conocimiento básico de modelado 3D para la demo.*

| MÓDULO | B — Lip Sync automático |
| :---- | :---- |
| **Tipo de problema** | Regresión / Clasificación |
| **Input** | Audio generado por el TTS |
| **Output** | Secuencia de visemas (posiciones de boca) por frame |
| **Destino del output** | Avatar Controller |
| **Features de audio** | MFCCs, espectrogramas, pitch, energía |
| **Modelos sugeridos** | Wav2Lip (pesado), mapeo determinista fonema-visema (ligero y preferido) |
| **Prioridad** | MEDIA — bonus si sobra tiempo en el proyecto de clase |

## **\> 4.3 Módulo C — Detección de emociones en voz del usuario**

**NOTE:** *Tercera opción para el proyecto de clase. Detecta el estado emocional del usuario desde su audio.*

**EN PAUSA (2026-10-01).** Con la entrada multimodal nativa (4.7) el LLM escucha el audio del usuario, tono incluido. Si una medición muestra que percibe bien la emoción de la voz, este módulo no se implementa. Lo que sigue es el diseño original.

| MÓDULO | C — Detección de emociones en voz |
| :---- | :---- |
| **Tipo de problema** | Clasificación |
| **Input** | Audio del usuario — en paralelo con STT, antes de transcripción |
| **Output principal** | Etiqueta de emoción del usuario → al LLM como contexto de sistema |
| **Output secundario** | Etiqueta de emoción → al Avatar Controller (el avatar reacciona al usuario) |
| **Features de audio** | MFCCs, pitch, energía, espectrogramas |
| **Datasets** | RAVDESS, CREMA-D, IEMOCAP |
| **Integración con LLM** | La emoción se inyecta en el system prompt: 'El usuario parece frustrado' |
| **Prioridad** | MEDIA — opción 3 para el proyecto de clase |

**NOTE:** *No se requiere un LLM especial. La emoción del usuario se inyecta como contexto en el prompt del sistema. El LLM ajusta su tono naturalmente sin fine-tuning adicional.*

**NOTE:** *Complementa al Módulo A: A detecta la emoción en el texto del usuario (qué dice) y C en su voz (cómo lo dice). Ambos emiten el mismo EmotionEvent (source = "user_voice" en C) y se fusionan antes de inyectarse al LLM (ver 4.1).*

## **\> 4.4 Módulos CV-A y CV-B — Computer Vision (opcionales)**

Capa completamente opcional. El sistema funciona perfectamente sin estos módulos. Se conectan al LLM sin modificar la arquitectura base. Disponibles solo en el producto Pro.

| MÓDULO | CV-A — Visión del entorno (cámara) |
| :---- | :---- |
| **Input** | Feed de cámara de hardware — activable/desactivable por el usuario |
| **Output** | Imagen procesada o descripción visual → al LLM como contexto multimodal |
| **Caso de uso** | '¿Cómo me queda esta camisa?' con cámara activa |
| **Enfoque técnico** | **Decidido (2026-10-01):** visión nativa del LLM (Gemma 4 E4B, sección 4.7), sin modelo de visión aparte |
| **Procesamiento** | Bajo demanda por frame — no video continuo |
| **Restricción crítica** | Sin cámara activa → el LLM responde que no puede ver. NUNCA genera respuestas visuales inventadas. |

| MÓDULO | CV-B — Visión de pantalla (PC Vision) |
| :---- | :---- |
| **Input** | Captura de pantalla del PC del usuario vía cliente ligero instalado |
| **Output** | Contexto de pantalla → al LLM para sugerencias y ayuda contextual |
| **Caso de uso** | El asistente comenta o ayuda con lo que el usuario hace en su PC |
| **Transporte** | Red local (LAN) — los datos nunca salen de la red del usuario |
| **Compatibilidad objetivo** | Windows, macOS, Linux (cliente ligero multiplataforma) |
| **Diferenciador vs Razer AVA** | AVA requiere USB-C a PC permanente. Este módulo es opcional vía red local. |

**NOTE:** *Decisión de producto: producto base sin cámara (\~$150-250 est.), producto Pro con CV-A y soporte CV-B (\~$300-450 est.). Ambos comparten la misma arquitectura de software.*

## **\> 4.5 Emoción del asistente — Tags inline del LLM**

**DECISIÓN (2026-09-30).** La emoción del asistente ya no la clasifica un modelo aparte: el LLM la declara con tags inline al generar su respuesta. Reemplaza el rol anterior del Módulo A (ver 4.1 para la razón). No requiere entrenamiento; es un contrato de prompt más un parser.

| COMPONENTE | Emotion Tag Parser |
| :---- | :---- |
| **Tipo** | Determinista (sin ML) |
| **Input** | Stream de tokens del LLM con tags inline |
| **Output 1** | Segmentos de texto limpio \+ emoción → TTS Engine |
| **Output 2** | EmotionEvent por cada cambio de emoción del asistente → Avatar Controller |
| **Configuración** | config/emotions.json — repertorio de emociones (fuente única; ruta sobrescribible con MONIKA\_EMOTIONS\_CONFIG) |
| **Implementación** | src/monika/emotion/tag\_parser.py (EmotionTagParser: feed(chunk) / finish(), callbacks on\_emotion / on\_segment) · prompt.py genera el bloque del system prompt |

**— Formato del tag**

◆  `<emocion>` al inicio de cada segmento. Opcionalmente con intensidad: `<joy:0.6>` (0–1; si no se indica, 1.0).

◆  Ejemplo: `<joy> ¡Claro que sí! <curiosity> Oye, ¿y para qué lo necesitas?`

◆  Un tag aplica hasta el siguiente tag o hasta el fin del turno. Si la respuesta empieza sin tag, se usa el default del repertorio (neutral).

◆  Los tags nunca llegan al TTS ni a los subtítulos: el parser los elimina del texto.

**— Repertorio configurable (config/emotions.json)**

Una sola fuente de verdad. Cada emoción define:

◆  description, que se inserta en el system prompt para que el LLM sepa cuándo usarla, igual que la descripción de una tool;

◆  aliases, sinónimos que el parser normaliza (p. ej. happy → joy);

◆  avatar, el preset de expresión del modelo 3D;

◆  tts, los parámetros de tono del TTS Engine.

La lista de emociones que ve el LLM se genera desde este archivo, nunca se hardcodea en el prompt.

**RULE:** Agregar una emoción no requiere reentrenar nada, pero sí requiere que exista su expresión en el avatar y su estilo en el TTS. Una emoción sin assets no se habilita (enabled: false). El repertorio real es el que el avatar y el TTS saben representar.

**— Emoción del usuario: sin tag propio (decisión 2026-10-17)**

El LLM percibe la emoción del usuario (texto o voz) y la refleja en **su propia** emoción y en lo que dice: si el usuario está triste, responde `<love:0.8> Lo siento mucho, aquí estoy contigo.` No hay un tag ni un EmotionEvent aparte para el usuario.

◆  Del 2026-10-16 al 2026-10-17 el LLM empezaba cada respuesta con `<user:clase>`. Se quitó porque ningún módulo lo consume: el avatar y el TTS usan la emoción del asistente, que ya es la reacción empática. Tampoco servía para que el avatar reaccionara mientras escucha, porque el tag llega al inicio de la respuesta, junto con el del asistente.

◆  **Tres pilares:** *seguridad*, no se genera un registro del estado emocional del usuario; *velocidad*, unos 5 tokens menos antes de la primera palabra hablada (la diferencia no se midió aparte); *calidad*, la emoción del asistente mejora al quitarlo (re-medición abajo).

◆  Lo que sí se conserva es la medición de que el LLM percibe la emoción del usuario (92% contra 68% del Módulo A, 4.1), en evals/user\_emotion/, que usa el tag solo como forma de medir.

◆  **Re-medición sin `<user:…>`** (evals/tag\_adherence/, 2026-10-17, Gemma 4 E4B con flash attention y mmproj, 22 escenarios × 3):

| Corrida | 1ª emoción plausible | Mixtos con cambio | Tags válidos | Idioma equivocado | TTFT p50 |
| :---- | :---- | :---- | :---- | :---- | :---- |
| 2026-10-16, con emoción del Módulo A inyectada | 92.4% | 100% | 100% | 0% | 59 ms |
| 2026-10-17, con `<user:…>` | 86.4% | 66.7% | 100% | 0% | 50 ms |
| **2026-10-17, sin `<user:…>` (actual)** | **89.4%** | **100%** | **100%** | **0%** | **49 ms** |

La diferencia con la primera corrida es un solo escenario: "Estoy bien." (es\_fine\_but\_sad, 1 de 3), que tenía inyectada una tristeza que el texto no contiene; sin ella el LLM lee el texto tal cual. El escenario del tag escrito por el usuario vuelve a 2 de 3 plausibles, sin respuestas enojadas.

◆  **Tag escrito por el usuario:** con `<user:…>`, un `<anger>` escrito a propósito llevaba al LLM a declarar `<user:anger>` y responder enojado (3 de 3). Sin el tag del usuario ya no pasa (0 de 3 respuestas enojadas). Además solo podía ocurrir con texto escrito; con voz no aplica.

◆  **Consideración abierta: tags de cierre.** Hoy un tag aplica hasta el siguiente tag o el fin del turno; no hay cierre (`</joy>`). Un cierre podría servir si un día una emoción debe aplicar solo a un fragmento y volver a la anterior sin que el LLM la repita. Por ahora no se ve necesario (sección 9.1).

**— Contrato común del EmotionEvent**

Hoy lo emite solo el Emotion Tag Parser (source = "assistant\_tag"). Los valores "user\_text" / "user\_voice" quedan en el contrato para un emisor futuro de la emoción del usuario (antes los Módulos A y C, y del 2026-10-16 al 2026-10-17 el tag `<user:…>`).

{"emotion": "str", "confidence": 0.0, "timestamp_ms": 0.0, "source": "assistant_tag | user_text | user_voice"}

Para source = "assistant_tag", confidence es la intensidad del tag.

**— Robustez**

◆  **Streaming:** un tag puede llegar partido entre tokens (`<jo` \+ `y>`). El parser retiene en buffer desde un `<` hasta cerrar el tag, con un largo máximo (si se excede, es texto normal).

◆  **Tags inválidos:** se resuelven primero por aliases; si no hay coincidencia, se usa el default (neutral) y se registra en el log. Si el runtime es llama.cpp, una gramática GBNF puede restringir los tags al repertorio.

◆  **Parpadeo:** el Avatar Controller mantiene cada expresión un tiempo mínimo configurable (p. ej. 1.5 s) y hace una transición suave entre expresiones. Los cambios más rápidos se agrupan.

◆  **LLMs pequeños:** el system prompt incluye 2–3 ejemplos few-shot del formato.

◆  **Segmentación para el TTS:** cada segmento de tag se divide además por límites de oración, para que el TTS arranque con la primera oración sin esperar al siguiente tag.

◆  **Tool calling:** los tags solo aplican al texto hablado. Las llamadas a herramientas del Orquestador no llevan tags, y mientras dura una tool el avatar muestra su estado de herramienta (sección 5.3), no una emoción.

◆  **Historial:** los mensajes del asistente se guardan en el historial *con* sus tags. Así el LLM ve su propio formato y lo mantiene consistente entre turnos.

◆  **Origen de los tags:** el parser solo procesa la salida del LLM. Si el usuario escribe algo como `<anger>`, llega al LLM como texto normal y nunca se interpreta como evento.

## **\> 4.6 LLM local dentro del proceso**

**DECISIÓN (2026-10-01).** El LLM se carga **dentro del mismo proceso** de MONIKA con llama-cpp-python (motor llama.cpp, modelos GGUF). No hay servidor ni puerto. Reemplaza el diseño inicial con servidor HTTP local (descartado el mismo día). Justificación por los tres pilares:

◆  **Seguridad de los datos del usuario:** no hay ningún puerto que otro programa de la máquina, o una página web en el navegador, pueda usar para leer o mandar prompts. No hay superficie de ataque que configurar ni proteger con claves.

◆  **Velocidad:** cero costo de comunicación entre procesos. Medido en el equipo de desarrollo, el HTTP local costaba \~0.4 ms al inicio y \~6 µs por token; es poco, pero en hardware modesto ese costo de CPU crece y aquí no se paga.

◆  **Calidad:** igual que con servidor. Además se usa una gramática GBNF que garantiza el formato de tags (ver abajo).

**Riesgo aceptado:** si el motor falla (sin memoria de GPU, error del backend), cae todo el proceso. Mitigación: fijar n\_ctx, capas en GPU y tamaño de modelo según el hardware, y validar al arrancar. Si en la práctica aparecen fallos, el LLM puede pasar a un proceso hijo comunicado por pipe del sistema operativo (sin puertos).

**Backend de GPU: Vulkan.** llama-cpp-python se compila con `CMAKE_ARGS="-DGGML_VULKAN=on"`. Es el backend que funciona en más GPUs (NVIDIA, AMD, Intel y varias ARM), lo que importa para el dispositivo final, y no requiere el CUDA toolkit (5.25 GB). La diferencia de velocidad contra CUDA se mide en la evaluación.

| COMPONENTE | LLM local |
| :---- | :---- |
| **Implementación** | src/monika/llm/engine.py — LocalLLM(cfg, repertorio).stream(messages) → Iterator\[str\] |
| **Configuración** | config/llm.json (model\_path, mmproj\_path, flash\_attn, n\_gpu\_layers, n\_ctx, temperature, max\_tokens, use\_grammar, seed, persona, pinned\_sha256, require\_pinned, llama\_cpp\_version); sobrescribible con MONIKA\_LLM\_MODEL\_PATH, MONIKA\_LLM\_MMPROJ\_PATH y MONIKA\_LLM\_CONFIG |
| **Modelos** | Archivos .gguf fuera del repo (por espacio, en /mnt/hdd en el equipo de desarrollo) |
| **Input** | Lista de mensajes {role, content} (system \+ historial \+ usuario). content es texto, o una lista de partes con imagen/audio si hay mmproj (4.7) |
| **Output** | Stream de fragmentos de texto → Emotion Tag Parser (4.5) |

**— Gramática GBNF de tags (src/monika/emotion/grammar.py)**

Se genera desde config/emotions.json y restringe el muestreo a `<emocion[:intensidad]> texto (<emocion[:intensidad]> texto)*`, solo con emociones habilitadas.

**DECISIÓN (2026-10-01, medida): desactivada por defecto (use\_grammar: false).** En la evaluación (3 modelos × 22 escenarios × 3 repeticiones) los modelos ya cumplen el formato solo con el prompt (100% tag inicial, 99–100% tags válidos, 0% pseudo-tags) y las respuestas salen idénticas con y sin gramática, pero la gramática las hace **3–5× más lentas** (p. ej. 62 vs 205 caracteres/s en Gemma 4 E4B). Se conserva como opción por si un modelo futuro no respeta el formato; el Tag Parser ya tolera tags inválidos.

**— Armado del prompt (src/monika/llm/prompt.py)**

◆  System prompt = personalidad (texto libre) \+ bloque de emociones generado desde config/emotions.json (4.5).

◆  **Idioma por turno:** cada mensaje del usuario lleva `[idioma: English]` / `[idioma: español]` (con texto escrito, la interfaz o un detector de idioma; con voz, ver 4.7). Medido: sin esta marca, con el system prompt en español, el 77–97% de las respuestas a mensajes en inglés salían en español; con ella, 0% en Qwen3.5-4B y Gemma 4 E4B.

◆  La emoción del usuario ya no se inyecta en el mensaje (antes `[emoción del usuario: sadness (0.81)]`, del Módulo A): el LLM la percibe por sí mismo y la refleja en su respuesta (4.5).

◆  Los mensajes del asistente se guardan en el historial con sus tags (4.5).

**— Verificación del modelo al cargar (2026-11-28)**

Antes de abrir cualquier .gguf (modelo y mmproj), el motor calcula su SHA-256 y lo compara con `pinned_sha256` de config/llm.json, indexado por nombre de archivo. Si no coincide, MONIKA no arranca. Si el archivo no está en la lista y `require_pinned` es true (el valor por defecto), tampoco. También se niega a arrancar si la versión instalada de llama-cpp-python no es `llama_cpp_version`. Los hashes fijados son los de ggml-org/gemma-4-E4B-it-GGUF en el commit b8093469, verificados contra Hugging Face (Etica, Artifact 3, EV-02). Es la condición C1 del Artifact 3.

◆  **Seguridad:** se verifica antes de cargar, así un archivo alterado o cambiado nunca llega al parser de GGUF de llama.cpp. Un archivo renombrado no evita la verificación: con otro nombre queda fuera de la lista y se rechaza; con el nombre fijado, el hash no coincide.

◆  **Velocidad:** medido en el equipo de desarrollo, el hash cuesta \~3 s (2.8 s el modelo de 4.6 GB y 0.3 s el mmproj), frente a los \~20 s de la carga. Ocurre una vez al arrancar, no por mensaje.

◆  Cambiar de modelo o de runtime implica actualizar el pin y repetir las evaluaciones (condición C2). Para comparar candidatos, `evals/tag_adherence/run.py --allow-unpinned` desactiva solo `require_pinned`. Un archivo fijado con un hash distinto se rechaza siempre.

**— Warmup al cargar**

El backend Vulkan compila sus shaders en el primer uso (\~20 s medidos en la RTX 4060 Ti). Por eso el motor hace una generación mínima al cargar (warmup, activado por defecto): el costo se paga al arrancar MONIKA y no en el primer mensaje del usuario. Con mmproj (4.7) el warmup cubre las tres modalidades (texto, una imagen y un audio de 1 s generados en memoria); el tiempo de cada una queda en `LocalLLM.warmup_by_modality`. Por la misma razón, en el dispositivo final el modelo debe estar en almacenamiento SSD: cargarlo desde un disco mecánico tomó \~20 s.

**— Bloques de razonamiento**

Algunos modelos (p. ej. los de tipo "thinking") emiten `<think>…</think>` antes de responder. El motor elimina esos bloques del stream, aunque lleguen partidos entre tokens, para que no lleguen al parser ni al TTS. Con la gramática activa el modelo no puede emitirlos, lo que además evita su latencia.

**— Evaluación de adherencia a tags (evals/tag\_adherence/)**

Antes de elegir el modelo se mide, con escenarios fijos EN/ES, con y sin gramática:

◆  tasa de respuestas que empiezan con tag válido y tasa de tags válidos;

◆  tags inventados o con formato incorrecto (`[joy]`, `*joy*`) que se filtrarían al TTS;

◆  cambios de emoción por respuesta (exceso de tags);

◆  si la primera emoción es plausible para el escenario;

◆  latencia: carga del modelo, tiempo al primer token y al primer EmotionEvent;

◆  idioma de la respuesta y uso de emojis (la respuesta va a voz).

**— Resultados (2026-10-01, RTX 4060 Ti, Vulkan, sin gramática, con idioma por turno, 66 respuestas por modelo)**

| Modelo (GGUF) | Tamaño / VRAM | 1ª emoción plausible | Idioma equivocado | Emojis | TTFT p50 | Respuesta p50 |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| Qwen3.5-2B Q4\_K\_M | 1.3 GB / — | 74% | 23% | 8% | 73 ms | 299 ms |
| Qwen3.5-4B Q4\_K\_M | 2.7 GB / 3.3 GB | 91% | 0% | 0% | 170 ms | 883 ms |
| Gemma 4 E4B Q4\_0 | 4.6 GB / 3.7 GB | 94% | 0% | 0% | 52 ms | 554 ms |

Los tres: 97–100% tag inicial, 99–100% tags válidos, 0% pseudo-tags. Qwen3.5-2B queda descartado por calidad (idioma y emojis). Detalle y respuestas completas en evals/tag\_adherence/results/.

**— Repetición con flash attention y mmproj (2026-10-16, Gemma 4 E4B, misma configuración)**

La entrada multimodal (4.7) exige flash attention y carga el proyector, así que se repitió la evaluación en las condiciones de producción:

| Configuración | 1ª emoción plausible | Mixtos con cambio | Idioma equivocado | TTFT p50 / p95 | Respuesta p50 |
| :---- | :---- | :---- | :---- | :---- | :---- |
| Sin flash attention (2026-10-01, 3 rep.) | 94% | 83% | 0% | 52 / 59 ms | 554 ms |
| Flash attention, sin mmproj (1 rep.) | 91% | — | 0% | 62 / 74 ms | 559 ms |
| Flash attention \+ mmproj, handler multimodal en todos los turnos (3 rep.) | 92% | 100% | 0% | 248 / 255 ms | 802 ms |
| **Flash attention \+ mmproj, texto por el handler de texto (3 rep., producción)** | **92%** | **100%** | **0%** | **59 / 69 ms** | **630 ms** |

En todas: 100% tag inicial, 100% tags válidos, 0% pseudo-tags, 0% emojis. Flash attention no cambia la calidad ni la velocidad. El handler multimodal de llama-cpp-python vacía la KV cache en cada llamada y re-evalúa el system prompt completo (\~+190 ms de TTFT), aunque el mensaje sea solo texto. Por eso el motor manda los turnos de solo texto por el handler de texto, que reutiliza el prefijo ya evaluado, y vacía la KV una vez después de cada turno con medios. Si no se vaciara, el reuso de prefijo podría tomar embeddings de imagen o audio por texto. Verificado: a temperatura 0, la conversación texto → imagen → texto da la misma respuesta que en un modelo recién cargado.

## **\> 4.7 Entrada multimodal nativa del LLM (voz, imagen, video)**

**DECISIÓN (2026-10-01).** La voz, las imágenes y el video del usuario entran **directo al LLM**, usando sus capacidades multimodales nativas, en lugar de pasar por módulos aparte (STT, Módulo C, módulo de visión que genera texto). Medido con Gemma 4 E4B, que acepta texto, imagen y audio de forma nativa; el video entra como frames. Justificación por los tres pilares:

◆  **Seguridad de los datos del usuario:** menos componentes procesan la voz y las imágenes del usuario, y no hay transcripciones ni descripciones intermedias. Todo sigue dentro del mismo proceso (4.6).

◆  **Velocidad:** desaparece la etapa de transcripción en serie antes del LLM (audio de 20 s → primer token en 0.27 s) y se carga un solo modelo en lugar de LLM + Whisper + clasificador de voz.

◆  **Calidad:** el LLM recibe la señal original (tono, pausas, contenido visual) en lugar de un texto que pierde información. La personalidad y los tags de emoción (4.5) se mantienen con entrada multimodal.

| COMPONENTE | Entrada multimodal |
| :---- | :---- |
| **Implementación** | llama-cpp-python, Gemma4ChatHandler \+ proyector multimodal (mmproj-gemma-4-E4B-it-Q8\_0.gguf, 560 MB, archivo aparte del modelo) |
| **Input** | Audio WAV ≤30 s, imágenes de cualquier proporción, video como frames a 1 fps (≤60 s), dentro del mensaje del usuario |
| **Requisito** | flash\_attn activado (ver hallazgos) |
| **Estado del código** | src/monika/llm/media.py (2026-10-16): `user_content(texto, images=[…], audio=[…])` arma el mensaje (medios primero, luego el texto con el contexto del turno); valida formato (png/jpg/webp, wav) y audio ≤30 s. Activo si config/llm.json tiene mmproj\_path. En el demo: `/imagen` y `/audio` |

**— Resultados (2026-10-01, RTX 4060 Ti, Vulkan, flash attention, evals/multimodal/)**

| Prueba | Resultado | 1er token | Total |
| :---- | :---- | :---- | :---- |
| Audio ES, 20 s (Wikipedia grabada) | Transcripción casi exacta; falla algún nombre propio | 0.27 s | 1.1 s |
| Audio EN, 1 s | Exacta | 0.13 s | 0.16 s |
| Imagen: gráfica del proyecto (fig05) | Correcta: qué muestra, clase mayor y cifras | 0.95 s | 3.9 s |
| Video: 10 frames a 1 fps | Entiende la secuencia y lee el texto; confunde una silueta | 1.2 s | 5.5 s |
| Imagen \+ personalidad de MONIKA | Respuesta breve con tags válidos | 0.32 s | 0.79 s |

VRAM total \~4.6 GB (3.7 GB solo texto). La primera vez que se usa cada modalidad, Vulkan compila sus shaders (hasta \~10 s medidos); el warmup (4.6) incluye una imagen y un audio. Con la caché de shaders del driver ya poblada, el warmup completo midió 0.7 s (texto 0.33 s, imagen 0.22 s, audio 0.16 s) y la carga del modelo 2.2 s.

**— Hallazgos**

◆  Sin flash attention, el encoder de visión pide un bloque de 2.35 GB de una vez y falla (ErrorOutOfDeviceMemory) aunque haya VRAM libre. Con flash attention funciona. Por eso `flash_attn: true` en config/llm.json. La evaluación de tags se repitió con flash attention (4.6, 2026-10-16): mismos resultados.

◆  El handler multimodal vacía la KV cache en cada llamada (+190 ms de TTFT). Los turnos de solo texto van por el handler de texto (4.6).

◆  **Historial:** en el demo, los medios de turnos anteriores quedan en el historial como una nota (`[el usuario mandó una imagen]`) y no como el archivo. Si no, cada turno siguiente volvería a codificarlos (\~1 s por imagen). El costo es que el modelo no puede volver a mirar la imagen ni oír el audio. Queda por decidir si conviene guardar también una descripción breve.

◆  De los finalistas de 4.6, solo Gemma 4 E4B tiene audio nativo: pasa a ser el modelo preferido.

**— Voz humana real: idioma y emoción (2026-11-28, evals/voice\_real/)**

Corpus públicos con voz real, convertidos a WAV 16 kHz mono como un micrófono: FLEURS (las mismas 60 frases leídas en inglés y en español latinoamericano, 120 clips) y RAVDESS (24 actores dicen "Kids are talking by the door" con 7 emociones, 168 clips). Se usó el prompt de producción, Gemma 4 E4B fijado (4.6) y 1 corrida.

| Texto que acompaña al audio | Responde en inglés (voz EN) | Responde en español (voz ES) |
| :---- | :---- | :---- |
| Nada (**producción hoy** con voz sin texto) | **6.7%** | 100% |
| `[idioma: el mismo del audio]` | 0% | 100% |
| `[idioma: English]` correcto (requiere saber el idioma) | 85% | 100% |
| Detección por el LLM \+ marca | 90% | 100% |
| **Detección por el LLM \+ marca \+ "Reply in English." / "Responde en español."** | **100%** | **100%** |

◆  **Idioma (ESC-01 del Artifact 4):** con voz real en inglés y sin texto, MONIKA responde en español 93% de las veces. Es peor que con voces sintéticas (Artifact 4). Pedir "el idioma del audio" no ayuda. Lo que funciona es un paso previo: el mismo LLM identifica el idioma del audio (acertó 120/120) y el turno lleva la marca más una instrucción en ese idioma, lo que da 100% en los dos idiomas. Costo medido: **\~250 ms** por turno de voz (p50), porque el audio se codifica dos veces. TTFT de la respuesta con audio: \~380–410 ms.

◆  **Implementado (2026-11-28):** `LocalLLM.detect_language(partes_de_audio)` → `'en'`, `'es'` o None (prompt `LANGUAGE_ID_PROMPT`, temperatura 0, 4 tokens). `format_user_message(texto, lang=…, remind=True)` agrega después de la marca la instrucción en ese idioma (`LANGUAGE_REMINDERS`). Regla de los demos: si el turno trae texto, el idioma sale del texto, como antes. Si es solo voz, se detecta y se usa `remind=True`. Si la detección falla, el turno va sin marca. Se detecta en cada turno de voz, que es la configuración medida. Detectar una sola vez por conversación ahorraría los 250 ms, pero no está medido. evals/voice\_real/ usa estas mismas funciones.

◆  **Emoción por el tono (RAVDESS):** el LLM casi no la oye. Usado como clasificador, acierta 25% contra 14% de azar (el control solo con la transcripción da 14%: todo "neutral"). Reconoce neutral (96%) y algo de sorpresa (54%), pero anger, sadness y disgust dan 0%, y fear da 8%. Con el prompt de producción, la emoción percibida acierta 23%, y la del asistente casi siempre es neutral, aunque el tono sea triste o enojado. Con voz, el LLM percibe la emoción **por lo que se dice, no por cómo se dice**. Límite de la prueba: RAVDESS es actuado, solo en inglés y con una frase sin contenido emocional; en conversación real, el texto suele cargar la emoción.

**— Consecuencias para otros módulos**

◆  **STT:** deja de ser necesario para que el LLM entienda al usuario. Sí hace falta un VAD que detecte cuándo habla y corte el audio en turnos de ≤30 s. El idioma por turno, que antes daba el STT: medido (2026-11-28), sin marca responde en español al 93% de la voz en inglés. Hace falta el paso de detección (ver arriba).

◆  **Módulo A:** fuera del flujo desde 2026-10-16. El LLM percibe la emoción del usuario, también con voz, y la refleja en su respuesta (4.5). Del tono casi no la percibe (RAVDESS, 25% contra 14% de azar, ver arriba); la percibe por el contenido.

◆  **Módulo C:** en pausa (4.3). Medido con RAVDESS (2026-11-28): el LLM casi no percibe la emoción del tono. Si la emoción de la voz importa para el producto, el Módulo C vuelve a ser candidato. Esa decisión está pendiente (9.1).

◆  **CV-A / CV-B:** se resuelve a favor de la visión nativa del LLM, sin modelo de visión aparte. La restricción crítica se mantiene: sin cámara activa, el LLM no ve.

## **\> 4.8 Voz de salida (TTS) y avatar de la demo**

**DECISIÓN (2026-11-30): Piper como TTS para la primera versión funcional.** Kokoro y StyleTTS2 siguen como candidatos de calidad (4.1, histórico), pero Piper ya está probado en el proyecto (Artifact 4) y tiene voces en español y en inglés.

◆  **Seguridad:** corre en el mismo proceso, en CPU (onnxruntime). No usa red y no escribe audio en disco. Las voces se verifican por SHA-256 antes de cargar, igual que el LLM (4.6).

◆  **Velocidad (medido en el equipo de desarrollo):** es_MX-claude-high sintetiza 5.0 s de audio en 135 ms, y en_US-hfc\_female-medium 5.7 s en 136 ms (RTF ≈ 0.03). Las voces "high" de 114 MB (es_AR-daniela, en_US-lessac) tardan 4–5× más y no se usan. Carga: \~0.6 s por voz.

◆  **Calidad:** las voces son naturales para su tamaño, pero no tienen estilos emocionales. La emoción se expresa con la velocidad (`tts.speed` → `length_scale = 1/speed`). Piper no controla el tono, así que `tts.pitch` se ignora por ahora. El avatar carga la mayor parte de la expresión.

| COMPONENTE | TTS Engine |
| :---- | :---- |
| **Implementación** | src/monika/tts/ — `LocalTTS(TTSConfig.load()).synthesize(texto, lang, tts_params) → bytes WAV` |
| **Configuración** | config/tts.json (voz por idioma, `pinned_sha256`, `require_pinned`); sobrescribible con MONIKA\_TTS\_CONFIG |
| **Input** | Segment del Emotion Tag Parser (una oración, ya sin tags) \+ idioma del turno \+ `tts` de su emoción |
| **Output** | WAV mono 22.05 kHz, una oración por clip |

**Avatar de la demo (demo\_live/, 2026-11-30).** Holograma procedural en Three.js (r187, servido en local, sin CDN): un núcleo de luz con rostro, partículas, anillos y bloom. El color, el movimiento y la expresión cambian con cada EmotionEvent, y la boca sigue la amplitud del audio del TTS. Eso es el lip sync provisional; el Módulo B (4.2) sigue pendiente. El cambio de emoción se aplica cuando empieza a sonar su segmento, no cuando llega el texto, y respeta `min_hold_ms`. Tiene un modo pirámide (4 vistas para una pirámide holográfica de Pepper's ghost). Si se le da un modelo .vrm (VRoid Studio), lo muestra con expresiones por emoción, parpadeo y boca sincronizada (three-vrm 3.6). El archivo se lee en el navegador y no se sube a ningún lado.

◆  **Personaje VRM (2026-11-30):** tiene dos estilos. "Holograma" es semitransparente, teñido con el color de la emoción y conserva en parte los colores del modelo; lleva brillo de borde, líneas de escaneo, una banda que recorre el cuerpo, cortes de señal ocasionales y está sobre el proyector y las partículas. "Natural" muestra los colores originales del modelo. El personaje tiene postura por emoción (inclinar la cabeza, bajar los hombros, inclinarse hacia adelante), respiración, mirada a la cámara y reacciones al escuchar (asentir) y al pensar. Hay tres encuadres (cercano, medio, cuerpo entero); la pirámide usa cuerpo entero y se ajusta a la altura real del modelo (coronilla incluida). El personaje de MONIKA es original, hecho en VRoid Studio: `Avatars/Monika_demo.vrm`.

◆  **Puesta en escena de la demo (2026-11-30):** pantalla de inicio con «Iniciar» (el clic también habilita el audio del navegador). MONIKA aparece de abajo arriba desde el proyector, con una línea de luz y una ráfaga de partículas (`materialize()`; en estilo natural, al terminar se solidifica), y después saluda con la mano y con voz. **Gestos** sobre los huesos normalizados del VRM, mezclados con la postura de reposo: saludo, manos al pecho (*love*), brazos abiertos (*joy*/*admiration*/*optimism*), encogerse (*curiosity*/*disgust*), abrazarse (*sadness*/*fear*), brazos cruzados (*anger*), mano al mentón mientras piensa, y de vez en cuando un movimiento de mano al hablar. Cada gesto se lanza al empezar el clip de su emoción, como mucho uno cada 2.5 s. **Escucha:** mientras graba el micrófono, el nivel de la voz del usuario hace que se incline, ladee la cabeza, asienta, abra los ojos y brille más (también el holograma procedural); al enviar asiente («entendido»). **Guion** (`demo_live/static/guion.json`, botón Guion o teclas 1–9): el saludo es texto fijo con tags que va por `/api/say`, sin pasar por el LLM pero sí por el mismo parser y la misma voz, y la pestaña Pipeline lo indica; el resto son mensajes normales al LLM que muestran emociones distintas y el inglés.

◆  **Voces elegibles (2026-11-30):** `voice_options` en config/tts.json y selector «Voz» en demo\_live. Prueba de escucha con la misma frase (tiempo para ~7 s de audio en el equipo de desarrollo): Piper es\_MX-claude 0.2 s, **Piper es\_AR-daniela 0.7 s (elegida por oído, voz por defecto desde 2026-11-30)**, Kokoro «Dora» 1.5–2 s (CPU), Chatterbox Multilingual 3.8–4.2 s (GPU; ~2.5 s por frase corta en caliente y ~20 s la primera carga). Kokoro y Chatterbox necesitan Python 3.12/PyTorch y corren en un proceso aparte (`src/monika/tts/worker.py`), conectado por tubería: sin puertos, sin escribir en disco y con `HF_HUB_OFFLINE`. Todos los archivos de voz están fijados por SHA-256; los de Chatterbox se tomaron de la primera descarga (revisión `5bb1f6ee`), sin contrastar con el servidor. Chatterbox expresa la emoción con su parámetro `exaggeration` (por emoción, escalado por la intensidad del tag) y conserva su marca de agua inaudible (Perth).

## **\> 4.9 Personalidad configurable y estado de ánimo**

**DECISIÓN (2026-11-30): la personalidad es un conjunto de rasgos que se cambian en vivo.** Siempre fue parte de la identidad de MONIKA (el antiguo `logit_bias` de Módulo A, 4.1). Ahora vive en el prompt del LLM.

◆  **Rasgos (0–1):** alegría, irritabilidad, melancolía, sarcasmo, rencor, calidez y verbosidad (`src/monika/llm/personality.py`, `config/personality.json` con 6 presets: Equilibrada, Dulce, Sarcástica, Gruñona, Melancólica, Tsundere). Cada rasgo en banda baja o alta añade una instrucción concreta al prompt de sistema (`build_system_prompt(persona, rep, personality)`); la banda media no añade nada. La persona de config/llm.json dejó de fijar «cálida y breve», porque eso ahora lo deciden los rasgos.

◆  **Carácter:** MONIKA tiene opiniones y humor y no responde como una asistente servil. Si la insultan, se molesta y contesta en el mismo tono: puede ser cortante, grosera o decir palabrotas. Sus límites: no insulta a nadie por su origen, género, religión u orientación, no amenaza y no da instrucciones peligrosas.

◆  **Estado de ánimo («molestia», 0–1):** sube cuando MONIKA responde con `anger` o `disgust` (más con irritabilidad alta) y por turno pierde una fracción `0.85 − 0.7·rencor`. Mientras pasa de 0.15, cada mensaje del usuario lleva un recordatorio (`[tu estado: …]`). Así se mantiene el resentimiento aunque el usuario se disculpe, y el prompt de sistema no cambia en cada turno (caché del prefijo). Medido (misma conversación: saludo, insulto y dos disculpas): con «Gruñona» la molestia queda en 0.70 → 0.53 → 0.83 y no perdona; con «Dulce», 0.44 → 0.10 → 0.02 y perdona a la primera. TTFT 80–470 ms.

◆  **Interfaz (demo\_live):** botón «Personalidad» con presets, sliders, la barra de molestia (también en el HUD como «MOLESTA») y «Hacer las paces». `POST /api/personality` rehace el prompt de sistema sin borrar el historial y se aplica desde el siguiente mensaje.

◆  **Pendiente:** la persona y el carácter cambian el prompt de producción, así que hay que repetir la evaluación de tags (condición C2) y la de sesgo del Artifact 4 con el carácter nuevo.

## **\> 4.10 Herramientas de consulta (primera versión)**

**DECISIÓN (2026-11-30): primera versión de herramientas, de solo lectura, con un router en lugar de llamadas nativas.** Es lo mínimo de §5 que hace falta para la demo. Las llamadas nativas de Gemma funcionaron en el Artifact 6, pero meterlas en el streaming con tags es más riesgo que el que permite el plazo.

◆  **Hora y fecha:** siempre, sin red (`[ahora: …]` en el mensaje del turno).

◆  **Con «🌐 Internet» encendido (apagado por defecto):** antes de responder, una llamada corta del LLM con gramática fija (`LocalLLM.route_tool`, salida `ninguna` o `herramienta|consulta`) elige entre clima (Open-Meteo, aquí o en una ciudad), noticias (Google News RSS, últimas 24 h), buscar (Wikipedia) y ubicación (por IP con geojs: si mueven a MONIKA de lugar, lo detecta; se renueva cada 10 min). El resultado entra solo en el mensaje de ese turno. Medido: el router acierta 8/8 (incluido «¿Y en Tokio?» por contexto y una pregunta en inglés) en 184–443 ms, y la consulta tarda 0.2–1.1 s.

◆  **Seguridad (aplica el Artifact 6, R1–R3, en el ejecutor y no en el prompt):**
  - lista blanca de servidores, solo HTTPS y solo GET, sin claves ni cuentas;
  - los parámetros que vienen del modelo tienen como máximo 80 caracteres;
  - solo sale la consulta, nunca la conversación;
  - el texto recibido se limpia de HTML, de delimitadores del chat template y de marcas que imiten las nuestras, y se recorta a 1200 caracteres;
  - los datos web **no entran al historial** (el ataque W05 llegó por una página guardada ahí);
  - el Pipeline muestra cada consulta, el servidor al que fue y su tiempo, y la cabecera cambia a «Internet activado».

  Esto contradice en parte «todo local»: con el interruptor encendido sale la consulta (y la IP al servicio de geolocalización). Por eso está apagado por defecto y es visible.

| COMPONENTE | Herramientas de consulta |
| :---- | :---- |
| **Implementación** | src/monika/tools/ — `WebTools().run(herramienta, consulta, lang) → ToolResult`; `now_context()`, `tool_context(result)` |
| **Router** | `LocalLLM.route_tool(contenido_del_usuario, historial) → (herramienta, consulta)` con `TOOL_ROUTER_GRAMMAR` |
| **Tests** | tests/test_tools.py (red simulada: lista blanca, límites, limpieza, fallos) |

# **// 5\. TOOL CALLING Y HERRAMIENTAS EXTERNAS**

El LLM puede invocar herramientas externas mediante un orquestador de tool calling. El LLM decide qué herramienta usar, el orquestador la ejecuta, recibe el resultado y lo devuelve al LLM para incorporarlo en la respuesta.

## **\> 5.1 Principio de privacidad**

Los datos personales del usuario (historial, archivos, preferencias, memoria) NUNCA salen del dispositivo. Solo salen al exterior las queries específicas para cada herramienta.

**RULE:** Los datos del usuario son intocables. Solo sale del dispositivo la query mínima necesaria para cada tool. Nunca el historial, nunca la memoria, nunca archivos personales.

## **\> 5.2 Herramientas previstas**

▸ Búsqueda web en tiempo real.

▸ Envío y lectura de correos electrónicos.

▸ Gestión de recordatorios y calendario.

▸ Listas de tareas y notas.

▸ Consultas a APIs de terceros (clima, noticias, etc.).

## **\> 5.3 Estados visuales del avatar durante tool calling**

Cuando el orquestador activa una herramienta, envía una señal al Avatar Controller para que el modelo 3D refleje visualmente la acción. Ejemplos:

▸ **El avatar muestra una lista y va anotando los ítems.**Lista de tareas:

▸ **El avatar muestra un carrito que se va llenando.**Lista de compras:

▸ **El avatar muestra una animación de 'pensando' o buscando.**Búsqueda web:

▸ **El avatar hace un gesto de confirmación.**Correo enviado:

**NOTE:** *Estos estados son mejora progresiva. La funcionalidad base no depende de ellos — son animaciones adicionales del render.*

# **// 6\. AVATAR, MODELO 3D Y PERSONALIZACIÓN**

## **\> 6.1 Modelo 3D**

Para fases iniciales, un modelo low-poly funciona como demo. Requisitos técnicos mínimos:

▸ Soporte de blend shapes o morph targets para expresiones faciales.

▸ Rig de boca compatible con visemas para lip sync.

▸ Animaciones de estado: idle, hablando, escuchando, pensando, usando herramienta.

▸ Exportable a formato compatible con el motor de render elegido (Blender, Unity, Three.js, Godot).

## **\> 6.2 Sincronización de emociones y animaciones**

El Avatar Controller recibe señales de múltiples módulos y resuelve conflictos de estado de forma coherente:

▸ **Define la emoción del avatar (expresión facial, postura) a partir de los tags del LLM, con tiempo mínimo de permanencia por expresión.**Emotion Tag Parser:

▸ **Define el movimiento específico de la boca frame a frame.**Módulo B:

▸ **Emoción del usuario (texto y voz): el avatar puede reaccionar empáticamente mientras escucha, antes de que el LLM responda.**Módulos A y C:

▸ **Señala qué herramienta está activa para activar animaciones contextuales.**Orquestador:

## **\> 6.3 Marketplace de personalización**

En la fase de producto, los usuarios personalizan su asistente vía marketplace comunitario:

▸ **Avatares creados por la comunidad o el equipo oficial. Cada avatar declara qué presets de expresión trae; las emociones de config/emotions.json cuyo preset falte se deshabilitan automáticamente para ese avatar (sección 4.5).**Modelos 3D:

▸ **Packs de TTS con distintas voces, tonos y acentos.**Voces:

▸ **Configuraciones de system prompt que definen el carácter del asistente. La personalidad también determina qué emociones usa y con qué frecuencia, sin tocar el modelo del Módulo A.**Personalidades:

**NOTE:** *Seguridad crítica: las personalidades (system prompts de comunidad) deben pasar por revisión o sandboxing antes de aplicarse. Un system prompt malicioso podría comprometer el comportamiento del asistente.*

# **// 7\. ANÁLISIS COMPETITIVO**

El mercado de asistentes con avatar está emergiendo. El competidor más directo es Razer AVA, que comparte varias características pero con diferencias arquitectónicas importantes.

| Producto | Precio aprox. | Holograma | Cámara | Local/Cloud | Notas |
| :---- | :---- | :---- | :---- | :---- | :---- |
| Razer AVA | $20 depósito (final TBD, H2 2026\) | Sí (5.5") | PC Vision Mode | Cloud / PC requerida | Requiere Windows PC siempre |
| Amazon Echo Show 11 | \~$170-220 | No | Sí (videollamadas) | Cloud | Sin holograma ni IA local |
| Amazon Echo Show 8 | \~$140-180 | No | Sí | Cloud | Gama media |
| Google Home | \~$100-130 | No | No | Cloud | Sin visión ni holograma |
| Nuestro — Base | \~$150-250 (est.) | Sí | No | 100% local | Autónomo, sin PC |
| Nuestro — Pro | \~$300-450 (est.) | Sí | CV-A \+ CV-B opt. | 100% local | Con visión, marketplace |

## **\> 7.1 Ventajas diferenciales**

▸ **Funciona sin estar conectado a una PC.**Autonomía total:

▸ **Procesamiento 100% local, sin suscripción cloud obligatoria.**Privacidad real:

▸ **Precio accesible sin cámara, premium con visión completa.**Modelo de dos productos:

▸ **La comunidad puede crear y compartir modelos, voces y personalidades.**Marketplace abierto:

▸ **El cliente de PC funciona en Windows, macOS y Linux.**Multiplataforma para CV-B:

## **\> 7.2 Desventajas a considerar**

▸ Razer AVA tiene el respaldo de una marca establecida y mayores recursos de desarrollo.

▸ Correr todo localmente limita la potencia del LLM vs modelos en la nube.

▸ El precio final de Razer AVA (aún no anunciado) puede afectar el posicionamiento.

# **// 8\. STACK TECNOLÓGICO PRELIMINAR**

Candidatos para cada capa del sistema. Decisiones finales se toman durante la implementación de cada módulo.

| Capa | Opciones principales | Notas |
| :---- | :---- | :---- |
| LLM local | llama.cpp en proceso (llama-cpp-python, Vulkan) — decidido 2026-10-01 | Modelos GGUF cuantizados; sin servidor (4.6) |
| Entrada multimodal (voz, CV) | Nativa del LLM: Gemma 4 E4B \+ mmproj — decidido 2026-10-01 | Audio, imagen y video sin modelos aparte (4.7) |
| Detección de voz (VAD) | Por elegir | Corta los turnos de audio (≤30 s) que van al LLM. STT (Whisper, Vosk) solo si lo requiere el Módulo A (4.7) |
| Text to Speech | Coqui TTS, Piper, Kokoro | Piper muy liviano para edge |
| Emoción del usuario | La percibe el LLM y la refleja en su respuesta — decidido 2026-10-16 (sin tag propio desde 2026-10-17) | Módulo A (DistilBERT multilingüe INT8) queda solo para el proyecto de clase (4.1) |
| Emoción del asistente | Tags inline del LLM \+ parser determinista | Repertorio en config/emotions.json |
| Emoción voz (Módulo C) | En pausa: el LLM escucha el audio (4.7) | Si hace falta: CNN \+ MFCCs o wav2vec2, con RAVDESS / CREMA-D |
| Lip Sync (Módulo B) | Visemas deterministas, Wav2Lip | Determinista preferido por latencia |
| Render 3D | Three.js, Unity, Godot | Three.js para prototipo web |
| Tool calling | LangChain, LlamaIndex, custom | Custom recomendado para mayor control |
| Comunicación entre módulos | Sockets, API REST local, pipes | Por definir — decisión conjunta |

# **// 9\. DECISIONES PENDIENTES Y PRÓXIMOS PASOS**

## **\> 9.1 Pendientes técnicos**

▸ Definir qué módulo(s) se implementarán para el proyecto de clase — pendiente aprobación de docentes.

▸ Elegir el motor de render 3D para el prototipo inicial.

▸ Definir el modelo base de LLM local (tamaño vs calidad según hardware objetivo).

▸ ~~Evaluar LLM multimodal ligero para CV vs módulo CV-a-texto separado.~~ Decidido (2026-10-01): visión nativa del LLM (4.7).

▸ Diseñar el modelo 3D base (low poly) para la demo.

▸ Definir protocolo de comunicación entre módulos (sockets, pipes, API REST local) — decisión conjunta.

▸ Repertorio final de emociones del asistente (config/emotions.json): ¿las 10 actuales o se agregan otras (p. ej. surprise, pride, playful, embarrassment)? Depende de los assets del avatar y del TTS elegido.

▸ Mapear los parámetros tts de cada emoción al TTS elegido (Kokoro no tiene estilos emocionales nativos; evaluar velocidad/pitch o StyleTTS2). Primera versión (2026-11-30, 4.8): Piper con la velocidad por emoción; el tono todavía no.

▸ ~~Emoción del usuario con entrada por voz (4.7): medir si el LLM la percibe del tono con audios reales (RAVDESS / CREMA-D o grabaciones propias).~~ Medido con RAVDESS (2026-11-28): casi no la percibe (ver "Emoción del tono de voz" más abajo). ~~Elegir entre las opciones (a), (b) y (c).~~ Decidido (2026-10-16): la percibe el LLM (4.5). Se mide con evals/user\_emotion/.

▸ Medir la percepción de la emoción del usuario (evals/user\_emotion/) con mensajes cortos y ambiguos dirigidos al asistente; el set actual es fácil para un LLM (4.1).

▸ ~~(Prioridad baja) Que un tag escrito a propósito por el usuario (`<anger>`) no cambie la emoción de la respuesta.~~ Resuelto al quitar `<user:…>` (2026-10-17, 4.5): 0 de 3 respuestas enojadas. La entrada nunca lleva tags del sistema; solo la salida del LLM.

▸ Considerar tags de cierre (`</joy>`) si alguna emoción debe aplicar solo a un fragmento (4.5). Por ahora no se ve necesario.

▸ ~~Repetir la evaluación de tags (4.6) con flash attention, requerido por la visión.~~ Hecho (2026-10-16): mismos resultados (4.6).

▸ ~~Entrada multimodal en src/monika/llm/: audio e imagen en el mensaje, warmup de las tres modalidades y el mmproj en config/llm.json.~~ Hecho (2026-10-16, 4.7). Falta video (frames) en src/.

▸ Voz desde micrófono real: VAD y turnos de más de 30 s. ~~Idioma de la respuesta sin la marca~~ Medido (2026-11-28, 4.7): sin marca falla (6.7% en inglés). Implementada (2026-11-28): detección por el LLM con la marca y la instrucción, en src/ y en los dos demos (100%, +250 ms).

▸ Emoción del tono de voz: el LLM casi no la percibe (RAVDESS, 25% contra 14% de azar, 4.7). Decidir si basta con la emoción del contenido o si se retoma el Módulo C. Falta medir con voz real en español y en conversación.

▸ Validar la adherencia al formato de tags con el LLM local elegido (tasa de tags válidos, uso excesivo de cambios).

▸ ~~Ampliar el set manual del Módulo A con mensajes conversacionales cortos…~~ Sin efecto: el Módulo A salió del flujo (4.1). El set nuevo de mensajes cortos se usa para medir la percepción del LLM.

## **\> 9.2 Pendientes de producto**

▸ Esperar precio final de Razer AVA (H2 2026\) para ajustar estrategia de pricing.

▸ Definir especificaciones de hardware objetivo para el dispositivo físico.

▸ Diseñar el sistema de moderación del marketplace de personalidades.

▸ Definir SO y stack del cliente ligero para CV-B (multiplataforma).

## **\> 9.3 Próximos pasos inmediatos**

▸ Enviar propuesta de proyecto a docentes y esperar aprobación.

▸ ~~Comenzar con el Módulo A: buscar dataset, definir modelo, entrenar clasificador base.~~ Hecho (DistilBERT multilingüe, F1-macro 0.544).

▸ Crear modelo 3D low poly simple en Blender para usar como demo del paper.

▸ ~~Documentar resultados del Módulo A en formato de paper científico.~~ Borrador listo (Modulo A/main.tex); reenfocar la motivación a emoción del usuario.

▸ ~~Implementar el Emotion Tag Parser y el generador del system prompt desde config/emotions.json.~~ Hecho (2026-10-01): src/monika/emotion/ (tag\_parser, repertoire, prompt), con tests en tests/.

▸ ~~Agregar detector.classify(text) al Módulo A~~ (hecho). ~~Moverlo a src/~~ Sin efecto: el Módulo A salió del flujo (2026-10-16).

▸ LLM local en proceso (src/monika/llm/, 4.6) y banco de evaluación de tags (evals/tag\_adherence/) implementados (2026-10-01). ~~Compilar llama-cpp-python con Vulkan, descargar modelos GGUF candidatos, correr la evaluación con y sin gramática.~~ Hecho. model\_path fijado en Gemma 4 E4B (2026-11-28).

▸ Demo de punta a punta en vivo (demo\_monika.py, 2026-10-01) y prueba multimodal de Gemma 4 E4B (evals/multimodal/). Decisión de entrada multimodal nativa (4.7).

▸ Entrada multimodal (imagen y audio) en src/monika/llm/ y en el demo, evaluación de tags repetida con flash attention (2026-10-16). Siguiente: medir con voz real (frases completas EN/ES) el idioma de la respuesta sin `[idioma: …]` y si el LLM percibe la emoción del audio (4.7).

▸ Entorno de prueba en tiempo real (demo\_live/, 2026-10-17): interfaz web local sobre el pipeline real (LLM en proceso → Emotion Tag Parser), con micrófono (mantener para hablar o manos libres con un detector de energía provisional), imagen, avatar provisional que respeta min\_hold\_ms y voz opcional del navegador solo con voces locales. Es herramienta de desarrollo: escucha solo en 127.0.0.1, valida Host y Origin y no guarda nada en disco; la arquitectura de producción sigue sin puertos (4.6).

▸ Módulo A fuera del flujo; el LLM percibe la emoción del usuario (2026-10-16, 4.1). Se quita el tag `<user:…>` porque ningún módulo lo usaba (2026-10-17, 4.5).

▸ Modelo fijado en config/llm.json: Gemma 4 E4B Q4\_0 con su mmproj. El motor verifica el SHA-256 de los dos archivos y la versión de llama-cpp-python antes de cargar (2026-11-28, 4.6). Cierra la condición C1 del Artifact 3.

\[ FIN DEL DOCUMENTO — v1.5 — Octubre 2026 \]
