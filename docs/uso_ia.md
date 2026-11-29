# Uso de IA en el proyecto

El equipo usó un asistente de código en Cursor para armar el repositorio a partir de la ficha, el paquete de fuentes y los labs 1 y 2. Para la Entrega 1 también usó Perplexity para esbozar objetivos y subobjetivos de la arquitectura Medallion; Cursor contrastó esa propuesta contra el repo ya implementado y se descartó lo que pedía rehacer el medallón (carpetas nuevas, dbt/YAML, SHA de ingesta, campos en inglés).

## Qué hizo el asistente

- Escribió el pipeline Bronze, Silver y Gold, la auditoría Audit-Write-Audit-Publish, el entrenamiento, el NLP, el Text-to-SQL, el RAG, el agente y la app Streamlit.
- Redactó el manual de `docs/interno/` porque el paquete no trae el manual de la cátedra. Está marcado como material del equipo.
- Con Perplexity: definimos objetivos Medallion genéricos. Con Cursor realizamos un checklist rúbrica → artefacto en la memoria técnica.

## Qué ya quedó corrido

El 29/11/2026 (y antes el 10/11) el pipeline publicó 74.804 captaciones y la bitácora quedó escrita. Las cinco pantallas se abrieron en el navegador: el tasador devolvió un precio, el mercado mostró las barras desde cero, el pipeline listó la auditoría en verde, el chat citó `sugerir_precio` y la bitácora mostró el experimento descartado.

## Qué hay que verificar a mano

- Que `python -m src.pipeline` publique y que `artifacts/auditoria/latest.json` diga `"publicado": true`.
- Que la bitácora tenga la línea base, dos familias y el experimento del precio del dueño como descartado.
- Que una sugerencia en la app use barrio, metros y tipología, y que el pedido del dueño no cambie el precio sugerido salvo en el desvío y la alerta.
- Que el SQL del chat sea un `SELECT` y que el manual cite un fragmento (`manual_tasacion-00N`).
- Que una alerta pase de `propuesta` a `aprobada` solo con el botón.
- Los percentiles de USD/m², la tasa de duplicados y los barrios sin delito, que salen de los datos y no de un número puesto a mano.

## Qué no se delegó

La etiqueta (tasación en USD/m²), el alcance CABA y la decisión de no usar el pedido del dueño como feature están en la ficha y en el contrato. Si un número de la bitácora contradice esa decisión, manda la decisión de negocio y se documenta el resultado.
