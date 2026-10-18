# Flujo de datos · Precio a sugerir al captar (CABA)

Diagrama de la Entrega 0: de fuentes a respuesta. Alineado al mapa del laboratorio (medallion → ramas desde Gold → agente).

```mermaid
flowchart TD
  CAT[Catálogo de avisos]
  CAP[Captaciones]
  HIS[Historial de publicación]
  OPS[Visitas / reservas / operaciones]
  DOC[Manual de tasación · Entrega 4]

  CAT --> BRONZE
  CAP --> BRONZE
  HIS --> BRONZE
  OPS --> BRONZE
  DOC --> BRONZE

  BRONZE["1-bronze · crudos"]
  BRONZE --> SILVER["2-silver · limpios / CABA"]
  SILVER --> GOLD["3-gold · listos para usar"]

  GOLD --> ML["Features y ML · modelo tabular"]
  ML --> NLP["NLP · suma el texto"]
  GOLD --> T2SQL["Text-to-SQL · consulta Gold"]
  DOC --> RAG["RAG · busca en documentos"]

  NLP --> AGENTE
  T2SQL --> AGENTE
  RAG --> AGENTE

  PREGUNTA[Pregunta o evento] -.-> AGENTE
  AGENTE["Agente · decide y actúa"]
  AGENTE --> RESPUESTA[Respuesta o acción]
```

## Lectura en una frase

Unimos el **mercado publicado** (catálogo) con el **momento de captación** (precio dueño / tasación) y, cuando exista, el **desenlace** (cierre), para devolver al asesor un **precio a sugerir** antes de publicar en CABA.
