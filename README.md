# Laboratorio Integrador · TPI - Loompy

**Cátedra:** Ciencia de Datos 2026  
**Equipo:** `Loompy` (Equipo 1)  
**Situación:** **1. Precio a sugerir al captar**  
**Área:** Tasaciones · **Alcance:** CABA  

> Del dato a la decisión: sugerir un precio de publicación cuando una inmobiliaria captura un inmueble en CABA.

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

Cuando una inmobiliaria **captura** un inmueble (firma con el propietario), necesita **sugerir un precio de publicación**. Hoy esa decisión suele basarse en la intuición del asesor, el pedido del dueño y comparables armados a mano. Un precio mal calibrado atrasa la venta, genera consultas que no cierran o deja plata sobre la mesa.

Nuestro proyecto construye, de punta a punta, la capa de datos y el modelo/herramientas para **estimar un precio sugerido al momento de la captación**, acotado a **CABA**, y después exponerlo vía Text-to-SQL, RAG (manual de tasación) y un agente.

El detalle de la formulación está en [`ficha.md`](ficha.md) (Entrega 0).

---

## Entregas del laboratorio

| Versión | Entrega | Fecha | Presentación | Estado | Artefacto |
| --- | --- | --- | --- | --- | --- |
| `v0` | Pre-entrega | **27/10** | Ficha en el repo | En curso | [`ficha.md`](ficha.md) |
| `v1` | Ingeniería de datos | **03/11** | Repo + memoria técnica | Pendiente | [`notebooks/01_ingenieria_datos.ipynb`](notebooks/01_ingenieria_datos.ipynb) |
| `v2` | Feature engineering y ML | **10/11** | Repo + bitácora | Pendiente | [`notebooks/02_feature_ml.ipynb`](notebooks/02_feature_ml.ipynb) |
| `v3` | NLP | **22/11** | Repo + video demo 3-5 min | Pendiente | [`notebooks/03_nlp.ipynb`](notebooks/03_nlp.ipynb) |
| `v4` | Text-to-SQL y RAG | **29/11** | Repo + video demo 3-5 min | Pendiente | [`notebooks/04_text2sql.ipynb`](notebooks/04_text2sql.ipynb), [`notebooks/04_rag.ipynb`](notebooks/04_rag.ipynb) |
| `v5` | Agentes | **24/11** | Exposición | Pendiente | [`notebooks/05_agentes.ipynb`](notebooks/05_agentes.ipynb) |

**Cierre del lab:** presentación única del proyecto completo el **01/12**. Las fechas de entregas parciales son puntos de control / tutorías, no cierre duro.

---

## Estructura del repositorio

```
.
├── ficha.md                 # Entrega 0 (documento vivo)
├── README.md
├── requirements.txt
├── docs/
│   └── diagrama_flujo.md    # Flujo fuentes → respuesta (pedido en Entrega 0)
├── data/
│   ├── 0-raw/               # Fuentes tal como llegan
│   ├── 1-bronze/            # Ingesta cruda
│   ├── 2-silver/            # Limpio, unificado, CABA
│   ├── 3-gold/              # Tablas de la situación
│   └── README.md
├── notebooks/               # Cuadernos de las entregas (v1-v5)
│   ├── 01_ingenieria_datos.ipynb
│   ├── 02_feature_ml.ipynb
│   ├── 03_nlp.ipynb
│   ├── 04_text2sql.ipynb
│   ├── 04_rag.ipynb
│   └── 05_agentes.ipynb
├── artifacts/               # Salidas consumibles (modelos, índice RAG, logs del agente)
├── src/                     # Código compartido (pipelines, utils)
└── slides/                  # Presentaciones / demos
```

**Cómo se comunican las entregas** (como en el mapa del lab: Gold abre en ramas; NLP sigue a Features/ML):

| De → a | Qué se pasa | Dónde vive |
| --- | --- | --- |
| v1 → todos | Tablas Gold (y Silver si hace falta) | `data/3-gold/` |
| v2 → v3 | Features tabulares + modelo/línea base | `data/3-gold/` + `artifacts/modelo_tabular/` |
| v2/v3 → v5 | Modelo de precio (tabular, luego con texto) | `artifacts/modelo_*/` |
| v4 → v5 | Conector Text-to-SQL + índice/RAG | `artifacts/text2sql/`, `artifacts/rag/` |
| v4 ⟂ v3 | En paralelo sobre Gold; **no** se encadenan entre sí | ambos leen `data/3-gold/` |

No se pasan DataFrames en memoria entre notebooks: siempre archivos en `data/` o `artifacts/`.

---

## Dataset

El paquete de la cátedra está en `data/0-raw/` (`catalogo_avisos.csv`, feed, red NEA, CRM SQLite, historial y el resto). El pipeline usa catálogo, feed, NEA, historial y el CRM. `entrenamiento.csv` es el archivo de los labs anteriores y no entra al medallón.

Recorte de Gold: CABA, venta, Departamento, PH y Casa. Etiqueta: USD por m² de la tasación.

---

## Cómo ejecutar

### Opción A: Con Docker (un solo comando)

1. *(Opcional)* Copiar `.env.example` a `.env` y completar `GROQ_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Levantar el contenedor:
   ```bash
   docker compose up --build
   ```
   - La aplicación queda disponible en `http://localhost:8501`.
   - Si están solo los artefactos versionados (`gold.duckdb` y `artifacts/`), el contenedor hidrata automáticamente los `.parquet` requeridos y levanta en segundos.
   - Para forzar la reconstrucción completa del pipeline desde `data/0-raw/`:
     ```bash
     RUN_PIPELINE=1 docker compose up --build
     ```

### Opción B: Ejecución local (sin Docker)

1. Crear el entorno e instalar:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Copiar `.env` con `GROQ_API_KEY` (no se commitea). `GROQ_MODEL` por defecto es `openai/gpt-oss-120b`, con `openai/gpt-oss-20b` de respaldo. Los ids `llama-3.3-70b-versatile` y `llama-3.1-8b-instant` dejaron de estar en el plan de desarrollador en agosto de 2026.
3. Correr, en este orden:
   ```powershell
   python -m src.pipeline
   python -m src.train
   python -m src.nlp
   python -m src.rag
   streamlit run app/Inicio.py
   ```
4. Los notebooks de `notebooks/` leen lo publicado y vuelven a correr el paso si falta el artefacto.

La app tiene cinco pantallas: Tasador, Mercado, Pipeline, Chat y Bitácora. Tasador, chat y bitácora importan `src/`, el mismo código que los notebooks.

---

## Checklist Entrega 0 (`v0`) - control **27/10**

- [x] `ficha.md` con los 7 puntos de la consigna
- [x] Diagrama de flujo (`docs/diagrama_flujo.md`)
- [ ] Revisión interna del equipo + tag `v0`
- [ ] Actualizar la ficha con observaciones de issues de GitHub

---

## Referencias

- Consigna del laboratorio integrador (cátedra CD2026).
- Properati Argentina Dataset (Kaggle) - catálogo de avisos usado en labs 1 y 2.
- Labs previos del equipo: `lab1-loompy`, `lab2-loompy`.
