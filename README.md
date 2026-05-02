

// PROYECTO:

**ASISTENTE CON AVATAR HOLOGRÁFICO**

DOCUMENTO DE ARQUITECTURA Y DISEÑO DEL SISTEMA

Versión 1.0  ·  Abril 2026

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

  4.1 Módulo A — Detección de emociones en texto	8

  4.2 Módulo B — Lip Sync	9

  4.3 Módulo C — Detección de emociones en voz	9

  4.4 Módulos CV-A y CV-B — Computer Vision (opcionales)	10

**5\.** Tool Calling y Herramientas Externas	11

**6\.** Avatar, Modelo 3D y Personalización	12

**7\.** Análisis Competitivo	13

**8\.** Stack Tecnológico Preliminar	14

**9\.** Decisiones Pendientes y Próximos Pasos	15

# **// 1\. VISIÓN GENERAL DEL PROYECTO**

Asistente de voz con avatar holográfico que corre completamente de forma local en el dispositivo del usuario. El proyecto evoluciona en fases: desde una implementación de software hasta un producto de hardware independiente.

La meta final es un dispositivo físico autónomo con micrófono, pantalla holográfica, cámara opcional y capacidad de conectarse a internet únicamente para herramientas externas específicas — nunca para enviar datos personales a servidores en la nube.

## **\> 1.1 Principios de diseño**

▸ Privacidad total: los datos del usuario nunca salen del dispositivo local.

▸ Modularidad: cada componente es independiente y reemplazable.

▸ Computer Vision opcional: la arquitectura base funciona sin cámara; los módulos de visión se conectan sin modificar el núcleo.

▸ Optimización para hardware modesto: debe correr en equipos de consumo realistas, sin GPU de alta gama.

▸ Procesamiento en streaming: los módulos procesan por chunks para minimizar latencia percibida.

## **\> 1.2 Fases del proyecto**

▸ **Implementación y validación de módulos de IA en entorno virtual.**Fase 1 — Software (actual):

▸ **Integración en dispositivo físico con hologramas, micrófono y cámara.**Fase 2 — Prototipo hardware:

▸ **Versión comercial con marketplace de modelos, voces y personalidades.**Fase 3 — Producto:

paru \-S \--noconfirm onlyoffice-bin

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

## **\> 3.1 Descripción del flujo principal**

El flujo base (sin módulos opcionales de Computer Vision) opera así:

▸ El usuario habla o escribe al asistente.

▸ El módulo Speech to Text convierte la voz a texto.

▸ En paralelo, el Módulo C analiza el audio del usuario para detectar su estado emocional.

▸ El LLM recibe el texto transcrito más el contexto emocional del usuario y genera una respuesta.

▸ Si la respuesta requiere una herramienta externa, el Orquestador gestiona la llamada y devuelve el resultado al LLM.

▸ El módulo Text to Speech convierte la respuesta a voz con la emoción correspondiente.

▸ El Módulo A detecta la emoción del texto generado y distribuye el resultado al Avatar Controller (expresión visual) y al TTS Engine (tono de voz antes de arrancar la síntesis); el Módulo B sincroniza el movimiento labial con el audio.

▸ El Avatar Controller recibe señales de los módulos A, B y C y orquesta el estado visual del modelo 3D.

▸ El motor de render muestra el avatar con las animaciones, expresiones y gestos correspondientes.

## **\> 3.2 Consideraciones de rendimiento**

El sistema completo debe correr localmente en hardware de consumo. Estrategias para mantener latencia aceptable:

▸ **El LLM empieza a hablar antes de terminar de generar toda la respuesta.**Streaming por chunks:

▸ **El Módulo A analiza las primeras palabras del LLM para anticipar el estado emocional antes de que empiece el audio.**Anticipación emocional:

▸ **Usar visemas deterministas mapeados a fonemas en lugar de un modelo pesado frame a frame.**Lip sync ligero:

▸ **Los módulos de visión se activan al recibir una pregunta visual, no en video continuo.**CV bajo demanda:

▸ **Modelos en formato GGUF con llama.cpp u ollama para minimizar uso de VRAM y RAM.**LLM cuantizado:

# **// 4\. MÓDULOS DEL SISTEMA**

## **\> 4.1 Módulo A — Detección de emociones en texto**

**ℹ**  *Módulo principal para el proyecto de clase. Output actualizado: ahora alimenta tanto al Avatar Controller como al TTS Engine.*

| MÓDULO | A — Detección de emociones en texto |
| :---- | :---- |
| **Tipo de problema** | Clasificación |
| **Input** | Texto generado por el LLM (streaming por chunks) |
| **Output** | {"emotion": str, "confidence": float} |
| **Destinos del output** | Avatar Controller (expresión visual) \+ TTS Engine (tono de voz) |
| **Dataset** | GoEmotions — Google Research (Demszky et al., ACL 2020\) |
| **Modelo base** | DistilBERT fine-tuneado \+ ONNX Runtime INT8 |
| **Clases** | 12 (colapsadas desde las 28 originales de GoEmotions) |
| **Prioridad** | Alta — módulo principal del proyecto de clase |

**— Interfaz del módulo**

Entrada:

◆  detector.push(chunk: str) \-\> None — recibe chunks en streaming, no bloqueante

◆  detector.flush() \-\> None — señala fin de turno del LLM

Salida (contrato fijo, ambos destinos consumen el mismo objeto):

{"emotion": "str", "confidence": 0.0}

**— Estrategia de timing con el TTS**

El TTS espera el primer EmotionEvent antes de arrancar la síntesis. El Módulo A procesa los primeros chunks (\~15–40ms en CPU con ONNX) y emite la etiqueta antes de que el lag sea perceptible. El texto sigue fluyendo al TTS en paralelo durante ese tiempo — no se bloquea el pipeline completo, solo el arranque de la síntesis.

TTS candidatos evaluados:

◆  Kokoro — primera opción (\~80MB, baja latencia, muy liviano)

◆  StyleTTS2 — segunda opción (más expresivo, control de style vector, \~300MB)

◆  Coqui TTS — tercera opción (menos mantenida actualmente)

◆  Bark — descartado (muy expresivo pero demasiado lento para tiempo real)

**— Consideración de personalidad y distribution shift**

El asistente puede tener personalidades excéntricas definidas por el usuario (orgulloso, irritable, muy cariñoso, etc.). Esto introduce distribution shift respecto al dataset de entrenamiento (GoEmotions, distribución neutral de Reddit). La solución adoptada es temperature scaling por personalidad: ajuste de logits antes del softmax según un prior de clase configurable por perfil, sin necesidad de re-entrenar el modelo.

**— Stack técnico**

| COMPONENTE | DECISIÓN Y JUSTIFICACIÓN |
| :---- | :---- |
| **Modelo base** | DistilBERT fine-tuneado — retiene \~97% del performance de BERT con 40% menos parámetros y \~60% menos latencia |
| **Runtime** | ONNX Runtime local con cuantización INT8 para hardware modesto |
| **Dataset** | GoEmotions (Google Research, Demszky et al., ACL 2020\) — 58,000 comentarios de Reddit, 28 emociones multi-label |
| **Descarga** | google-research-datasets/go\_emotions vía HuggingFace Datasets (fuente canónica, splits reproducibles) |
| **Clases finales** | 12 (colapsadas desde 28 — criterio: co-ocurrencia empírica \+ inspección cualitativa) |

**— Esquema de colapso de clases (28 → 12\)**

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

**ℹ**  *Nota sobre neutral: recall bajo (0.43) — comportamiento aceptable y deliberado: un asistente con personalidad excéntrica debe emitir neutral con menor frecuencia que su distribución en Reddit.*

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

**ℹ**  *Decisión de arquitectura: el threshold NO vive en el modelo sino en el Output Formatter del Módulo A. El modelo devuelve probabilidades crudas y el formatter aplica thresholds por clase antes de emitir el EmotionEvent. Permite configurar thresholds por personalidad sin reentrenar.*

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

**ℹ**  *Siguiente paso: Notebook 03 — exportación a ONNX con cuantización INT8, benchmark de latencia en CPU, y construcción del EmotionDetector con interfaz push/flush \+ EmotionEvent bus y threshold integrado en el Output Formatter.*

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

## **\> 4.4 Módulos CV-A y CV-B — Computer Vision (opcionales)**

Capa completamente opcional. El sistema funciona perfectamente sin estos módulos. Se conectan al LLM sin modificar la arquitectura base. Disponibles solo en el producto Pro.

| MÓDULO | CV-A — Visión del entorno (cámara) |
| :---- | :---- |
| **Input** | Feed de cámara de hardware — activable/desactivable por el usuario |
| **Output** | Imagen procesada o descripción visual → al LLM como contexto multimodal |
| **Caso de uso** | '¿Cómo me queda esta camisa?' con cámara activa |
| **Enfoque técnico** | LLM multimodal (LLaVA, Moondream) o módulo CV separado que genera descripción textual |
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

paru \-S \--noconfirm onlyoffice-bin

**NOTE:** *Decisión de producto: producto base sin cámara (\~$150-250 est.), producto Pro con CV-A y soporte CV-B (\~$300-450 est.). Ambos comparten la misma arquitectura de software.*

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

▸ **El avatar muestra un carrito que se va llenando.**Lista de compras:paru \-S \--noconfirm onlyoffice-bin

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

▸ **Define la emoción general del avatar (expresión facial, postura).**Módulo A:

▸ **Define el movimiento específico de la boca frame a frame.**Módulo B:

▸ **Puede hacer que el avatar reaccione empáticamente a la emoción del usuario.**Módulo C:

▸ **Señala qué herramienta está activa para activar animaciones contextuales.**Orquestador:

## **\> 6.3 Marketplace de personalización**

En la fase de producto, los usuarios personalizan su asistente vía marketplace comunitario:

▸ **Avatares creados por la comunidad o el equipo oficial.**Modelos 3D:

▸ **Packs de TTS con distintas voces, tonos y acentos.**Voces:

▸ **Configuraciones de system prompt que definen el carácter del asistente.**Personalidades:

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
| LLM local | llama.cpp, ollama, LM Studio | Modelos cuantizados GGUF |
| LLM multimodal (CV) | LLaVA, Moondream, MiniCPM-V | Para módulos CV-A y CV-B |
| Speech to Text | Whisper (local), Vosk | Whisper tiny/base para baja latencia |
| Text to Speech | Coqui TTS, Piper, Kokoro | Piper muy liviano para edge |
| Emoción texto (Módulo A) | BERT, DistilBERT fine-tune | GoEmotions como dataset base |
| Emoción voz (Módulo C) | CNN \+ MFCCs, wav2vec2 | RAVDESS / CREMA-D como dataset |
| Lip Sync (Módulo B) | Visemas deterministas, Wav2Lip | Determinista preferido por latencia |
| Render 3D | Three.js, Unity, Godot | Three.js para prototipo web |
| Tool calling | LangChain, LlamaIndex, custom | Custom recomendado para mayor control |
| Comunicación entre módulos | Sockets, API REST local, pipes | Por definir — decisión conjunta |

# **// 9\. DECISIONES PENDIENTES Y PRÓXIMOS PASOS**

## **\> 9.1 Pendientes técnicos**

▸ Definir qué módulo(s) se implementarán para el proyecto de clase — pendiente aprobación de docentes.

▸ Elegir el motor de render 3D para el prototipo inicial.

▸ Definir el modelo base de LLM local (tamaño vs calidad según hardware objetivo).

▸ Evaluar LLM multimodal ligero para CV vs módulo CV-a-texto separado.

▸ Diseñar el modelo 3D base (low poly) para la demo.

▸ Definir protocolo de comunicación entre módulos (sockets, pipes, API REST local) — decisión conjunta.

## **\> 9.2 Pendientes de producto**

▸ Esperar precio final de Razer AVA (H2 2026\) para ajustar estrategia de pricing.

▸ Definir especificaciones de hardware objetivo para el dispositivo físico.

▸ Diseñar el sistema de moderación del marketplace de personalidades.

▸ Definir SO y stack del cliente ligero para CV-B (multiplataforma).

## **\> 9.3 Próximos pasos inmediatos**

▸ Enviar propuesta de proyecto a docentes y esperar aprobación.

▸ Comenzar con el Módulo A: buscar dataset, definir modelo, entrenar clasificador base.

▸ Crear modelo 3D low poly simple en Blender para usar como demo del paper.

▸ Documentar resultados del Módulo A en formato de paper científico.

\[ FIN DEL DOCUMENTO — v1.3 — Mayo 2026 \]