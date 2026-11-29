# Flujo de datos · Precio a sugerir al captar (CABA)

El Gold publicado es el único dataset que leen el modelo, el SQL y la app. Staging y cuarentena no se sirven.

```mermaid
flowchart TD
  CAT[Catalogo]
  FEED[Feed inmobiliarias]
  NEA[Red NEA]
  CAP[Captaciones]
  HIS[Historial]
  OPS[Reservas y operaciones]
  EXT[Subte verde delito y tipo de cambio]
  DOC[Manual de tasacion]

  CAT --> BRONZE
  FEED --> BRONZE
  NEA --> BRONZE
  CAP --> BRONZE
  HIS --> BRONZE
  OPS --> BRONZE
  EXT --> BRONZE
  DOC --> BRONZE

  BRONZE["Bronze"] --> SILVER["Silver esquema comun"]
  SILVER --> AUDIT1["Auditoria de filas"]
  AUDIT1 --> CUARENTENA["Cuarentena"]
  AUDIT1 --> STAGING["Gold staging"]
  STAGING --> AUDIT2["Auditoria del dataset"]
  AUDIT2 -->|falla| VIEJO["Publicado anterior"]
  AUDIT2 -->|pasa| GOLD["Gold publicado"]

  GOLD --> ML["Modelo tabular y texto"]
  GOLD --> T2SQL["Text-to-SQL"]
  DOC --> RAG["RAG"]
  ML --> AGENTE
  T2SQL --> AGENTE
  RAG --> AGENTE
  PREGUNTA[Pregunta o captacion] -.-> AGENTE
  AGENTE["Agente"] --> RESPUESTA[Precio respuesta o alerta propuesta]
  RESPUESTA --> HUMANO["Aprobacion humana"]
```

## Lineage (fuente → capa → producto)

| Fuente | Bronze | Silver / reglas | Gold publicado |
| --- | --- | --- | --- |
| Catálogo avisos | `catalogo_avisos.parquet` | Esquema común `avisos` (`origen=catalogo`); tipado, USD, lat/lon | Mercado + join a captación (`id_aviso`) |
| Feed inmobiliarias | `feed_inmobiliarias.parquet` | Mismo esquema (`origen=feed`); ids `FD-…` | Historial/ajustes por id feed; mercado si aporta CABA |
| Red NEA | `red_nea.parquet` | Mismo esquema (`origen=nea`) | **No** entra a Gold (fuera de CABA) |
| Captaciones CRM | `captaciones.parquet` | Parse fechas/precios; auditoría de filas | `gold_captaciones` (1 fila / captación) |
| Historial | `historial_publicacion.parquet` | Tipado | `gold_ajustes` (clave feed) |
| Reservas / operaciones | parquet CRM | — | `gold_desenlace` (evaluación, no feature) |
| Subte / verde / delito / FX | cache en `0-raw/externos` | Joins / distancias | columnas en `gold_captaciones` |
| Manual tasación | docs interno | `documentos` Silver | `gold_fragmentos` (RAG) |

Claves que **no** se mezclan: `id_captacion` (CRM) · `id_aviso` (catálogo) · id feed `FD-…` (historial).

## Lectura en una frase

Unimos el mercado publicado con la captación en CABA, auditamos antes de publicar el Gold, y de ahí sale el precio a sugerir, el SQL y el manual.
