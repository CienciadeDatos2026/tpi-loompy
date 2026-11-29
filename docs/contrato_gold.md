# Contrato de datos · `gold_captaciones_pricing_caba`

**Equipo:** Loompy  
**Tabla física:** `gold_captaciones` en `data/3-gold/publicado/gold.duckdb`  
**Grano:** una fila por captación  
**Alcance:** Capital Federal, operación venta, tipologías Departamento, PH y Casa  
**Patrón:** Audit-Write-Audit-Publish. Esta tabla solo existe en `publicado` si la auditoría del dataset pasó.

## Qué garantiza

- `id_captacion` es único.
- La provincia del aviso es Capital Federal y la operación es Venta.
- La tipología es Departamento, PH o Casa.
- La fecha de captación está parseada.
- Hay superficie usable entre 12 y 1.000 m², y la cubierta no supera a la total cuando ambas existen.
- La tasación es un número en USD mayor a cero.
- `usd_m2_tasacion` cae entre el percentil 1 y el percentil 99 del recorte de esa corrida. Los umbrales quedan en `auditoria.json`.
- Los comparables (`comparable_usd_m2`) son la mediana de avisos del mismo barrio y tipología publicados en los seis meses anteriores al mes de la captación. Se calculan una vez por barrio, tipología y mes: un aviso propio no mueve esa mediana.
- Quien entrena o muestra un precio lee esta tabla, no el staging ni la cuarentena.
- Los identificadores no son intercambiables entre sistemas: `id_captacion` es del CRM; `id_aviso` une con el catálogo; el historial de publicación (`gold_ajustes`) usa ids del feed (`FD-…`) y **no** se joinea como si fueran ids de catálogo.

## Campos

| Campo | Rol | Significado |
| --- | --- | --- |
| `id_captacion` | clave | Identificador de la captación en el CRM |
| `id_aviso` | clave | Aviso del catálogo vinculado |
| `id_inmobiliaria` | contexto | Inmobiliaria que captó. No entra al modelo |
| `fecha_captacion` | tiempo | Momento de la predicción |
| `mes_captacion` | tiempo | Mes, que es la resolución de los comparables |
| `barrio` | feature | Barrio del aviso (`l3` del catálogo) |
| `barrio_norm` | feature | Barrio sin acentos, para unir con el mapa del delito |
| `tipologia` | feature | Departamento, PH o Casa |
| `operacion` | alcance | Siempre Venta en esta tabla |
| `provincia` | alcance | Siempre Capital Federal |
| `ambientes`, `dormitorios`, `banos` | feature | Escala del inmueble |
| `m2_totales`, `m2_cubiertos` | feature | Superficies declaradas |
| `superficie_usable` | feature | Total si está en rango; si no, la cubierta |
| `ratio_cubierta` | feature | Cubierta / total cuando ambas existen |
| `lat`, `lon` | feature | Coordenadas del aviso. Si faltan, las distancias quedan vacías |
| `titulo`, `descripcion` | texto | Entran en la entrega 3, no en el modelo tabular |
| `dist_subte_m` | feature | Metros a la estación de subte más cercana |
| `dist_verde_m` | feature | Metros al centroide del espacio verde público de más de 10.000 m² más cercano |
| `indice_delito` | feature | Suma de delitos del barrio en los seis meses previos, dividida por 6. El archivo abierto es el de 2025, así que las ventanas de 2026 quedan parciales. Vacío si el barrio no está en el mapa oficial; 0 si está y no hubo delitos en la ventana |
| `comparable_usd_m2` | feature | Mediana de mercado previa. También es la línea base |
| `comparable_n` | feature | Cuántos avisos armaron esa mediana |
| `tipo_contrato` | contexto | Exclusiva o no. No entra al modelo |
| `plan_inmobiliaria` | contexto | Plan de suscripción. No entra al modelo |
| `apto_credito` | contexto | Flag de la publicación, normalizado |
| `precio_pedido_usd` | etiqueta de negocio | Lo que pide el dueño. Se muestra el desvío. No es feature |
| `tasacion_usd` | etiqueta | Tasación de la inmobiliaria |
| `usd_m2_tasacion` | **objetivo** | Tasación / superficie usable. Es lo que predice el modelo |
| `precio_publicacion_usd` | evaluación | Precio publicado del aviso, en USD. No es feature |
| `usd_m2_publicacion` | evaluación | Ese precio por m². No es feature |

## Tablas que acompañan y no se usan para entrenar

- `gold_desenlace`: reserva, cierre y días. Son el resultado, no el input.
- `gold_mercado_barrio` y `gold_mercado_mes`: precios publicados para gráficos y Text-to-SQL.
- `gold_ajustes`: historial de cambios de precio por id de feed (`FD-…`). No confundir con `id_aviso` del catálogo: un join directo feed↔catálogo por ese string es incorrecto.
- `gold_fragmentos`: fragmentos para el RAG. Incluye el manual de tasación y la normativa de `docs/referencia` (Ley 25.326, decreto 1558/2001, Código Civil y Comercial, Código Urbanístico y Código de Edificación). Cada fila guarda `id_fragmento`, `documento`, `version_manual` (hash corto del corpus), `seccion`, `tema`, `pagina`, `vigente`, `orden`, `n_fragmento` y el texto autocontenido. Si cambia el hash, el índice se reconstruye en una colección nueva y el puntero a la colección activa se mueve recién al terminar.

El precio de cierre, las consultas y los días en cartel no están en `gold_captaciones`.
