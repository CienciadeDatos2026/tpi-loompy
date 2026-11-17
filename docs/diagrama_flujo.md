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

## Lectura en una frase

Unimos el mercado publicado con la captación en CABA, auditamos antes de publicar el Gold, y de ahí sale el precio a sugerir, el SQL y el manual.
