# Laboratorio Integrador · TPI - LoomPy

**Cátedra:** Ciencia de Datos 2026  
**Equipo:** `Loompy` (Equipo 1)  
**Situación:** **1. Precio a sugerir al captar**  
**Área:** Tasaciones · **Alcance:** CABA (Venta · Departamento, PH y Casa)

> Del dato a la decisión: sugerir un precio de publicación fundamentado en datos de mercado cuando una inmobiliaria captura un inmueble en CABA, integrando ingeniería de datos, ML, NLP, RAG, Text-to-SQL y un agente autónomo con supervisión humana (HITL).

---

## Datos del equipo

- **Equipo:** `Loompy`
- **Situación asignada:** `1. Precio a sugerir al captar` (Tasaciones · CABA)
- **Integrantes (6):**
  1. **Castro, Mauricio Nicolás**
  2. **Lopez Gutierrez, Daniel Benjamin**
  3. **López, Tomas Agustin**
  4. **Martínez, Agustín Francisco**
  5. **Peralta Ruiz, Nadine Andrea**
  6. **Sandoval, Matías Agustín**

---

## Qué problema resolvemos

Cuando una inmobiliaria **captura** un inmueble (firma el mandato con el propietario), necesita **sugerir un precio de publicación**. Hoy esa decisión suele apoyarse en la intuición del asesor, el pedido del dueño y comparables armados a mano. Un precio mal calibrado estanca la publicación por sobreprecio o deja dinero sobre la mesa por subprecio.

**LoomPy** resuelve el circuito de punta a punta para **CABA** (operación **Venta**, tipologías **Departamento**, **PH** y **Casa**):

1. Construye una arquitectura **Medallion** auditada con **Audit-Write-Audit-Publish (AWAP)** que integra fuentes internas y geoespaciales públicas (GCBA / BCRA).
2. Estima el **USD/m² de tasación** y un **rango sugerido (piso–techo)** sin usar el precio pedido por el dueño ni variables post-publicación (evitando leakage y sesgos).
3. Incorpora señales del **título y la descripción** de los avisos mediante NLP.
4. Expone consultas analíticas sobre Gold vía **Text-to-SQL** con guardrails de solo lectura y consultas normativas/metodológicas vía **RAG** sobre el manual de tasación y normativa vigente.
5. Integra todo en un **agente autónomo ReAct** con memoria, verificación de alcance, mapa interactivo de CABA, generación de dossier para el propietario y alertas **Human-in-the-Loop (HITL)**, accesible desde una aplicación web en **Streamlit**.

El detalle de la formulación de negocio está en [`ficha.md`](ficha.md).

---

## Entregas del laboratorio

| Versión / Tag | Entrega | Fecha | Estado | Artefactos principales |
| --- | --- | --- | --- | --- |
| `v0` (`Pre-Entrega`) | Pre-entrega · Formulación del problema | **27/10** | **Completada** | [`ficha.md`](ficha.md) · [`docs/diagrama_flujo.md`](docs/diagrama_flujo.md) |
| `v1` (`Entrega1-IngenieriaDeDatos`) | Ingeniería de datos (Medallion + AWAP) | **29/11** | **Completada** | [`notebooks/01_ingenieria_datos.ipynb`](notebooks/01_ingenieria_datos.ipynb) · [`docs/memoria_tecnica.md`](docs/memoria_tecnica.md) · [`docs/contrato_gold.md`](docs/contrato_gold.md) · [`docs/informe_calidad_ultima_corrida.md`](docs/informe_calidad_ultima_corrida.md) |
| `v2` (`Entrega2-FeatureEngineeringyML`) | Feature engineering y ML tabular | **29/11** | **Completada** | [`notebooks/02_feature_ml.ipynb`](notebooks/02_feature_ml.ipynb) · [`src/feature_engineering/`](src/feature_engineering/) · [`artifacts/bitacora.json`](artifacts/bitacora.json) |
| `v3` (`Entrega3-NLP`) | NLP sobre título y descripción | **29/11** | **Completada** | [`notebooks/03_nlp.ipynb`](notebooks/03_nlp.ipynb) · [`src/nlp/`](src/nlp/) · [`artifacts/modelo_servido.json`](artifacts/modelo_servido.json) |
| `v4.1` (`Entrega4.1-RAG`) | RAG (manual y normativa) | **29/11** | **Completada** | [`notebooks/04_rag.ipynb`](notebooks/04_rag.ipynb) · [`src/rag/`](src/rag/) · [`eval/rag_casos.json`](eval/rag_casos.json) · [`docs/RAG.html`](docs/RAG.html) |
| `v4.2` (`Entrega4.2-TextToSQL`) | Text-to-SQL sobre Gold | **29/11** | **Completada** | [`notebooks/04_text2sql.ipynb`](notebooks/04_text2sql.ipynb) · [`src/text2sql/`](src/text2sql/) · [`artifacts/eval_text2sql.json`](artifacts/eval_text2sql.json) |
| `v5` (`Entrega5-Agentes`) | Agente autónomo + HITL + App | **29/11** | **Completada** | [`notebooks/05_agentes.ipynb`](notebooks/05_agentes.ipynb) · [`src/agents/`](src/agents/) · [`artifacts/eval_agente.json`](artifacts/eval_agente.json) |

**Cierre del lab (`Entrega-Final`):** presentación única del proyecto completo el **01/12**, integrando todos los módulos en la aplicación Streamlit (`app/`) y entorno Docker (`docker-compose.yml`).

---

## Arquitectura y resultados clave

### 1. Ingeniería de datos · Medallion + AWAP (`src/medallion/`)
- **Motor:** DuckDB + Parquet en ejecución local reproducible con un único comando (`python -m src.pipeline`).
- **Fuentes internas:** catálogo de avisos, feed de inmobiliarias, red NEA (esquema común en Silver, filtrada por geografía en Gold), historial de publicación y CRM SQLite (`captaciones`, `publicaciones`, `inmobiliarias`, `reservas`, `operaciones`). `entrenamiento.csv` no entra al medallón.
- **Enriquecimiento externo:** estaciones de subte, espacios verdes públicos (>10.000 m²) y mapa del delito de BA Data (GCBA), más tipo de cambio USD (BCRA), con caché local en `data/0-raw/externos/`.
- **Compuerta de calidad (AWAP):**
  - Silver unifica **1.205.245** avisos (**95.761** deduplicados para el mercado de comparables; tasa de repetidos **12,6%**).
  - De **104.054** captaciones en alcance (CABA · Venta · Departamento/PH/Casa), **74.804** pasan a Gold publicado (`data/3-gold/publicado/gold.duckdb`) y **29.250** quedan en cuarentena con motivo explícito.
  - Se validan **6 controles automáticos de dataset** (unicidad de `id_captacion`, geografía CABA, tipologías en alcance, nulos de etiqueta ≤ 2%, duplicados ≤ 45%, mínimo de filas ≥ 1.000) antes de publicar; umbrales calibrados p01–p99: **950–5.731 USD/m²**.

### 2. Feature Engineering, ML tabular y NLP (`src/feature_engineering/`, `src/nlp/`)
- **Validación temporal sin leakage:** corte el `2026-04-25` (**59.779** entrenamiento / **15.025** test). Target relativo `log(y / comparable_usd_m2)` para evitar drift temporal en modelos de árboles; los comparables usan una ventana móvil de 6 meses previos por barrio y tipología.
- **Evolución de modelos (evaluados en test, n = 15.025):**

| Experimento | Enfoque | MAE (USD/m²) | MAPE | Mediana \|error\| % | Decisión |
| --- | --- | ---: | ---: | ---: | --- |
| `comparacion_lab1_superficie` | Recta precio ~ superficie (Lab 1) | 548,34 | 23,35% | 18,40% | Comparación |
| `baseline_mediana_barrio` | Mediana histórica de barrio y tipología | 263,78 | 11,76% | 7,14% | Línea base |
| `ridge_tabular` | Ridge con target relativo `log(y / comparable)` | 170,21 | 6,55% | 4,96% | Candidato |
| `hgb_tabular` | HistGradientBoosting tabular + geoespacial | 146,51 | 5,78% | 4,62% | Elegido tabular (`v2`) |
| `tfidf_limpio_e_indicadores` | HGB + texto limpio (TF-IDF + LSI + indicadores léxicos) | **142,28** | **5,55%** | **4,53%** | **Modelo servido (`hgb_tfidf`)** |
| `stacking_tfidf_hgb` | Stacking 2 niveles Ridge OOF → HGB | 143,16 | 5,60% | 4,55% | Medido |
| `negativo_precio_dueno` | Incluyendo precio pedido por el dueño | 128,10 | 5,00% | 4,05% | **Descartado** (ancla sesgada) |

- También se evaluaron embeddings multilingües (`MiniLM`) en muestra (5.000 train / 1.500 test): no superaron al enfoque clásico por ≥ 1%, por lo que se priorizó `hgb_tfidf` por menor latencia y memoria.

### 3. RAG y Text-to-SQL (`src/rag/`, `src/text2sql/`)
- **RAG:** indexa **4.848 fragmentos** en ChromaDB (`paraphrase-multilingual-MiniLM-L12-v2`) cubriendo el manual interno de tasación (`docs/interno/manual_tasacion.md`) y normativa de referencia (`docs/referencia/`: Ley 25.326, Decreto 1558/2001, Código Civil y Comercial, Código Urbanístico y Código de Edificación). Combina búsqueda híbrida (densa + léxica con RRF) y versionado con gate de calidad. En los **37 casos** de [`eval/rag_casos.json`](eval/rag_casos.json): **Hit@k 1,00**, **Recall@k 0,926**, **cobertura de frases 1,00** y **abstención 1,00** (0 abstenciones incorrectas).
- **Text-to-SQL:** traduce preguntas analíticas en español a consultas DuckDB sobre `gold.duckdb` con guardrails estrictos (una sola sentencia `SELECT`/`WITH`, bloqueo de escritura/lectura de archivos y tablas prohibidas, `LIMIT` automático). Evaluación de 5 consultas de negocio ([`artifacts/eval_text2sql.json`](artifacts/eval_text2sql.json)): **5/5 ejecutadas correctamente**.

### 4. Agente autónomo y aplicación web (`src/agents/`, `app/`)
- **Orquestador ReAct multietapa** (LangChain + Groq, `openai/gpt-oss-120b` con respaldo automático `openai/gpt-oss-20b`), control previo de alcance (CABA · Venta · Depto/PH/Casa), verificador de respuestas, memoria de corto y largo plazo (`artifacts/agente/memoria_lp.json`) y mapa interactivo de CABA.
- **6 herramientas del agente:**
  - `sugerir_precio`: geocodifica la dirección/barrio, corre el modelo servido y devuelve precio sugerido, rango piso–techo, desvío frente al dueño y mapa.
  - `consultar_sql`: consultas históricas y analíticas sobre Gold.
  - `consultar_manual`: recuperación con citas verificables en el manual y normativa (RAG).
  - `consultar_memoria_largo_plazo`: recupera precedentes de tasaciones y decisiones HITL previas.
  - `proponer_alerta`: registra una alerta **HITL** en estado `propuesta` (`artifacts/acciones/acciones.csv`) cuando el pedido del dueño supera **+15%** el techo del rango; nunca se aprueba de forma automática.
  - `generar_informe_propietario`: genera un dossier ejecutivo descargable en HTML y Markdown (`artifacts/informes/`).
- **App Streamlit (`app/Inicio.py`):** navegación tipo Bento Grid con 5 pantallas que consumen directamente `src/` y los artefactos publicados:
  - **Tasador:** sugerencia de precio, rango y comparables para una captación individual.
  - **Mercado:** análisis exploratorio de precios y desvíos por barrio y tipología.
  - **Pipeline:** monitoreo de calidad de datos, embudo AWAP y auditoría de la última corrida.
  - **Chat:** interfaz conversacional con el agente, mapa CABA, descarga de informes y aprobación/rechazo HITL de alertas.
  - **Bitácora:** trazabilidad de experimentos tabulares y NLP, métricas y decisiones descartadas.

---

## Estructura del repositorio

```text
.
├── ficha.md                          # Entrega 0: formulación del problema
├── README.md
├── requirements.txt
├── Dockerfile / docker-compose.yml / docker-entrypoint.sh
├── .env.example
├── app/                              # Aplicación web Streamlit
│   ├── Inicio.py                     # Router SPA y Bento Grid
│   ├── estilo.py / graficos.py / iconos.py
│   └── pages/
│       ├── 1_Tasador.py
│       ├── 2_Mercado.py
│       ├── 3_Pipeline.py
│       ├── 4_Chat.py
│       └── 5_Bitacora.py
├── src/                              # Código modular compartido por notebooks y app
│   ├── config.py                     # Rutas, umbrales y configuración Groq
│   ├── pipeline.py                   # Entrypoint: python -m src.pipeline
│   ├── train.py / predict.py         # Entrenamiento e inferencia
│   ├── agent.py / llm.py             # Wrapper del agente y cliente Groq con fallback
│   ├── external.py / geo.py / features.py / parse.py
│   ├── medallion/                    # Bronze, Silver, Gold, AWAP y controles de calidad
│   ├── feature_engineering/          # Preprocesamiento, modelos tabulares y evaluación
│   ├── nlp/                          # Limpieza, TF-IDF/LSI, embeddings e inferencia
│   ├── rag/                          # Corpus, chunking, ChromaDB, búsqueda híbrida y eval
│   ├── text2sql/                     # Esquema, motor, guardrails, ejecutor y eval
│   └── agents/                       # Orquestador ReAct, tools, memoria, verifier, mapas
├── notebooks/                        # Cuadernos reproducibles (v1 a v5)
│   ├── 01_ingenieria_datos.ipynb
│   ├── 02_feature_ml.ipynb
│   ├── 03_nlp.ipynb
│   ├── 04_rag.ipynb
│   ├── 04_text2sql.ipynb
│   └── 05_agentes.ipynb
├── data/
│   ├── 0-raw/                        # Fuentes de la cátedra + cache externos
│   ├── 1-bronze/                     # Ingesta cruda en Parquet
│   ├── 2-silver/                     # Avisos unificados + cuarentena
│   ├── 3-gold/                       # _staging/ y publicado/ (gold.duckdb)
│   └── README.md
├── artifacts/                        # Modelos, bitácora, ChromaDB, auditoría, HITL e informes
├── eval/
│   └── rag_casos.json                # Benchmark de evaluación RAG (37 casos)
├── docs/
│   ├── diagrama_flujo.md / mapa_flujo.html
│   ├── memoria_tecnica.md
│   ├── contrato_gold.md
│   ├── informe_calidad_ultima_corrida.md
│   ├── RAG.html
│   ├── uso_ia.md
│   ├── interno/manual_tasacion.md
│   └── referencia/                   # Normativa legal y urbanística (PDF/MD)
└── slides/
```

**Comunicación entre entregas:** nunca se pasan DataFrames en memoria entre notebooks; cada etapa persiste sus salidas en `data/` o `artifacts/`.

| De → a | Qué se pasa | Dónde vive |
| --- | --- | --- |
| `v1` → todos | Tablas Gold auditadas y publicadas | `data/3-gold/publicado/` |
| `v2` → `v3` | Features tabulares, bitácora y línea base | `data/3-gold/publicado/` + `artifacts/modelo_tabular/` |
| `v2`/`v3` → `v5` | Modelo servido de precio (`hgb_tfidf`) | `artifacts/modelo_texto/` + `artifacts/modelo_servido.json` |
| `v4` → `v5` | Motor Text-to-SQL + índice RAG (ChromaDB) | `src/text2sql/`, `artifacts/rag/` |
| `v4` ⟂ `v3` | En paralelo sobre Gold (no encadenados entre sí) | Ambos leen `data/3-gold/publicado/` |

---

## Cómo ejecutar

### Opción A: Con Docker (recomendada)

1. *(Opcional, necesario para Chat / Text-to-SQL con LLM)* Copiar `.env.example` a `.env` y completar `GROQ_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Levantar el contenedor:
   ```bash
   docker compose up --build
   ```
   - La aplicación queda disponible en `http://localhost:8501`.
   - Con los artefactos versionados (`data/3-gold/publicado/gold.duckdb` y `artifacts/`), el contenedor hidrata automáticamente los `.parquet` requeridos y levanta en segundos.
   - Para forzar la reconstrucción completa del pipeline desde `data/0-raw/`:
     ```bash
     RUN_PIPELINE=1 docker compose up --build
     ```

### Opción B: Ejecución local (sin Docker)

1. Crear el entorno virtual e instalar dependencias:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python -m ipykernel install --user --name=tpi-loompy --display-name="Python (tpi-loompy)"
   ```
2. Configurar `.env` a partir de [`.env.example`](.env.example) con `GROQ_API_KEY` (no se commitea). Por defecto usa `GROQ_MODEL=openai/gpt-oss-120b` con respaldo automático `openai/gpt-oss-20b`.
3. Ejecutar el flujo completo (o saltar directamente a Streamlit si los artefactos ya están generados):
   ```bash
   python -m src.pipeline
   python -m src.train
   python -m src.nlp
   python -m src.rag
   streamlit run app/Inicio.py
   ```
4. Los notebooks en `notebooks/` usan el kernel **Python (tpi-loompy)**, se posicionan en la raíz del repo e importan el mismo código de `src/` que utiliza la app.

---

## Checklist de entregas (`v0` → `Entrega-Final`)

### Entrega 0 · Pre-entrega (`Pre-Entrega` · 27/10)
- [x] [`ficha.md`](ficha.md) completa con los 7 puntos de la consigna (problema, formulación de datos, costo de error, hipótesis, leakage, requisitos de Gold y 5 preguntas de la gerencia).
- [x] Diagrama de flujo fuente → decisión en [`docs/diagrama_flujo.md`](docs/diagrama_flujo.md) y [`docs/mapa_flujo.html`](docs/mapa_flujo.html).
- [x] Revisión interna del equipo, incorporación de observaciones y etiquetado (`Pre-Entrega`).

### Entrega 1 · Ingeniería de datos (`Entrega1-IngenieriaDeDatos` · 29/11)
- [x] Arquitectura Medallion (`Bronze` → `Silver` → `Gold`) reproducible con un solo comando (`python -m src.pipeline`).
- [x] Unificación de fuentes en esquema común en Silver (catálogo, feed y red NEA) con normalización de moneda vía BCRA y corrección de coordenadas `lat`/`lon`.
- [x] Enriquecimiento geoespacial con fuentes abiertas de BA Data (subte, espacios verdes >10.000 m², mapa del delito) y comparables point-in-time a 6 meses.
- [x] Patrón **Audit-Write-Audit-Publish (AWAP)**: auditoría por fila con envío a cuarentena (29.250 filas con motivo) y 6 controles automáticos de dataset antes de publicar (`data/3-gold/publicado/gold.duckdb`, `"publicado": true`).
- [x] Contrato de datos Gold ([`docs/contrato_gold.md`](docs/contrato_gold.md)), memoria técnica con análisis a escala 100× ([`docs/memoria_tecnica.md`](docs/memoria_tecnica.md)) e informe de última corrida ([`docs/informe_calidad_ultima_corrida.md`](docs/informe_calidad_ultima_corrida.md)).

### Entrega 2 · Feature engineering y ML (`Entrega2-FeatureEngineeringyML` · 29/11)
- [x] Split temporal sin leakage (`2026-04-25`: 59.779 train / 15.025 test) y target relativo `log(y / comparable_usd_m2)`.
- [x] Línea base medida (`baseline_mediana_barrio`: MAE 263,78 USD/m²) y comparación contra recta de Lab 1.
- [x] Dos familias de modelos evaluadas (`ridge_tabular` y `hgb_tabular`, elegido con MAE 146,51 USD/m²).
- [x] Bitácora de experimentos ([`artifacts/bitacora.json`](artifacts/bitacora.json)) con resultado negativo explicado y descartado (`negativo_precio_dueno`) y análisis de error por barrio y tipología.

### Entrega 3 · NLP (`Entrega3-NLP` · 29/11)
- [x] Limpieza de HTML, normalización Unicode/abreviaturas, stop words e indicadores léxicos de dominio sobre título y descripción (`src/nlp/`).
- [x] Comparación experimental frente al modelo tabular sin texto: TF-IDF + LSI + indicadores (`hgb_tfidf`, MAE 142,28 USD/m², promovido a modelo servido), stacking 2 niveles y embeddings multilingües (`MiniLM`).
- [x] Análisis de términos influyentes y registro del modelo servido en [`artifacts/modelo_servido.json`](artifacts/modelo_servido.json).

### Entrega 4 · Text-to-SQL y RAG (`Entrega4.1-RAG` y `Entrega4.2-TextToSQL` · 29/11)
- [x] **RAG:** ingesta del manual de tasación y normativa (`docs/referencia/`) en `gold_fragmentos` (4.848 fragmentos), indexación en ChromaDB (`paraphrase-multilingual-MiniLM-L12-v2`), búsqueda híbrida con RRF, citas por ID de fragmento y versionado con compuerta de calidad.
- [x] Evaluación del RAG en 37 casos ([`eval/rag_casos.json`](eval/rag_casos.json)): Hit@k 1,00, Recall@k 0,926, cobertura 1,00 y 0 abstenciones incorrectas.
- [x] **Text-to-SQL:** traducción español → DuckDB sobre Gold con guardrails estrictos de solo lectura (`SELECT`/`WITH`, tablas permitidas, `LIMIT` automático) y evaluación 5/5 sin error ([`artifacts/eval_text2sql.json`](artifacts/eval_text2sql.json)).

### Entrega 5 · Agentes (`Entrega5-Agentes` · 29/11) e Integración Final (`Entrega-Final` · 01/12)
- [x] Agente autónomo ReAct (`src/agents/`) con guardrail previo de alcance, verificador de respuestas, memoria de corto y largo plazo y mapa interactivo de CABA.
- [x] Integración de 6 herramientas (`sugerir_precio`, `consultar_sql`, `consultar_manual`, `consultar_memoria_largo_plazo`, `proponer_alerta` y `generar_informe_propietario`).
- [x] Supervisión humana (**HITL**) para alertas de sobreprecio (>+15% sobre techo) persistidas en [`artifacts/acciones/acciones.csv`](artifacts/acciones/acciones.csv) y aprobación manual desde la app.
- [x] Aplicación multipágina en Streamlit (`app/Inicio.py`), contenedor reproducible con Docker (`docker-compose.yml`), documentación de uso de IA ([`docs/uso_ia.md`](docs/uso_ia.md)) y tag `Entrega-Final`.

---

## Documentación y referencias

### Documentación del proyecto
- **Formulación y flujo:** [`ficha.md`](ficha.md) · [`docs/diagrama_flujo.md`](docs/diagrama_flujo.md) · [`docs/mapa_flujo.html`](docs/mapa_flujo.html)
- **Ingeniería de datos y calidad:** [`docs/memoria_tecnica.md`](docs/memoria_tecnica.md) · [`docs/contrato_gold.md`](docs/contrato_gold.md) · [`docs/informe_calidad_ultima_corrida.md`](docs/informe_calidad_ultima_corrida.md) · [`data/README.md`](data/README.md)
- **RAG, normativa y transparencia:** [`docs/RAG.html`](docs/RAG.html) · [`docs/interno/manual_tasacion.md`](docs/interno/manual_tasacion.md) · [`docs/referencia/README.md`](docs/referencia/README.md) · [`docs/uso_ia.md`](docs/uso_ia.md)

### Bibliografía de la cátedra (Ciencia de Datos 2026)
- **Ingeniería de datos y arquitecturas:**
  - Konieczny, B. *Data Engineering Design Patterns* (O'Reilly) — en particular Cap. 2 (Ingesta), Cap. 3 (Manejo de errores / cuarentena), Cap. 4 (Idempotencia), Cap. 9 (Calidad de datos y patrón **Audit-Write-Audit-Publish**) y Cap. 10 (Observabilidad).
  - Strengholt, P. *Building Medallion Architectures* y *Data Management at Scale* (Cap. 4: *Data Product Management*, O'Reilly).
  - Reis, J. & Housley, M. *Fundamentals of Data Engineering* (Caps. 1–3, O'Reilly).
  - Dehghani, Z. *Data Mesh: Delivering Data-Driven Value at Scale* (Cap. 1, O'Reilly).
  - Schiller, R. *Data Engineering Best Practices* (Cap. 4: *Architecture Principles*).
- **Feature Engineering, ML y NLP:**
  - Zheng, A. & Casari, A. *Feature Engineering for Machine Learning* (Caps. 1 y 3, O'Reilly).
  - Ozdemir, S. *Feature Engineering Bookcamp* (Manning).
  - Galli, S. *Python Feature Engineering Cookbook* (Packt).
  - Vajjala, S., Majumder, B., Gupta, A. & Surana, H. *Practical Natural Language Processing* (O'Reilly).
- **IA Generativa, RAG y Agentes:**
  - Albada, M. *Building Applications with AI Agents* (Caps. 1 y 2, O'Reilly).
  - Huyen, C. *AI Engineering* (Cap. 6: *RAG and Agents*, O'Reilly).
  - Kimothi, A. *A Simple Guide to Retrieval Augmented Generation* (Manning).
  - Nika, M. *Building AI Products* (Cap. 1: *The Role of AI Product Managers*).
  - Koenigstein, N. *Transformers: The Definitive Guide* (O'Reilly).

### Marco normativo indexado en RAG (`docs/referencia/`)
- **Ley Nacional N.º 25.326** — *Régimen Legal de Protección de los Datos Personales (Habeas Data)* y **Decreto Reglamentario N.º 1558/2001** (P.E.N.).
- **Código Civil y Comercial de la Nación** (disposiciones aplicables a contratos y corretaje inmobiliario).
- **Código Urbanístico de la Ciudad Autónoma de Buenos Aires** (GCBA, texto actualizado 2024).
- **Código de Edificación de la Ciudad Autónoma de Buenos Aires** (GCBA).

### Fuentes de datos y APIs públicas
- **Consigna y paquete de fuentes:** Laboratorio Integrador CD2026 (`catalogo_avisos.csv`, `feed_inmobiliarias/`, `red_nea/`, `historial_publicacion.csv`, `crm_properati.sqlite`), basado en el **Properati Argentina Dataset** (Kaggle).
- **Gobierno de la Ciudad de Buenos Aires (BA Data — Datos Abiertos):**
  - Estaciones de Subte (SBASE): `estaciones_de_subte.csv`
  - Espacios Verdes Catastrales (Secretaría de Desarrollo Urbano): `espacios-verdes-catastrales.csv`
  - Mapa del Delito (Ministerio de Justicia y Seguridad): `delitos_2025.csv` / `delitos_2026.csv`
- **Banco Central de la República Argentina (BCRA):** API de Estadísticas Cambiarias v1.0 (`Cotizaciones/USD`) para normalización histórica ARS → USD.
- **Antecedentes del equipo:** repositorios previos `lab1-loompy` y `lab2-loompy`.

### Tecnologías y herramientas principales
- **Datos y almacenamiento:** Python 3.12, [DuckDB](https://duckdb.org/), Apache Parquet (`pyarrow`), `pandas`, `numpy`.
- **Machine Learning y NLP:** `scikit-learn` (`HistGradientBoostingRegressor`, `Ridge`, `TfidfVectorizer`, `TruncatedSVD`), `feature-engine`, `beautifulsoup4`, `joblib`.
- **RAG, LLM y Agentes:** [ChromaDB](https://www.trychroma.com/), `sentence-transformers` (`paraphrase-multilingual-MiniLM-L12-v2`), `pypdf`, [LangChain](https://www.langchain.com/) + `langchain-groq` ([Groq API](https://console.groq.com/), `openai/gpt-oss-120b` / `openai/gpt-oss-20b`).
- **Aplicación y despliegue:** [Streamlit](https://streamlit.io/), Docker y Docker Compose.
