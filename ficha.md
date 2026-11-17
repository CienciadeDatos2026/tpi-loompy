# Ficha · Entrega 0 - Precio a sugerir al captar

**Equipo:** Loompy  
**Situación:** 1. Precio a sugerir al captar  
**Área:** Tasaciones · **Alcance:** CABA  
**Versión del documento:** `v0` (pre-entrega)  
**Documento vivo:** se actualiza al inicio de cada entrega con lo aprendido y con observaciones de la cátedra.

---

## 1. El problema en sus palabras

Cuando una inmobiliaria **captura** un inmueble (el dueño decide publicar con ellos), el asesor tiene que **proponer un precio de publicación**. Esa decisión se toma **en cada captación nueva** (evento a evento; no es un informe mensual de gerencia).

Hoy la toman con:

- el precio que **pide el dueño**;
- la **tasación informal** del asesor (comparables de memoria / portales);
- presión comercial por cerrar el mandato.

Si el precio sale alto, el aviso no genera consultas útiles y la inmobiliaria siente que “el portal no trae demanda”. Si sale bajo, el dueño vende por debajo del mercado y se erosiona la confianza. En ambos casos el portal pierde: inmobiliarias que no renuevan la suscripción CRM y un catálogo con avisos que no convierten.

Lo que pedimos construir es una **sugerencia de precio al momento de captar**, fundada en datos de mercado de CABA, para que el asesor (y más adelante un agente) tenga un ancla cuantitativa antes de publicar.

---

## 2. El problema como problema de datos

| Dimensión | Definición |
| --- | --- |
| **Entidad** | Una **captación** de inmueble en CABA: el momento en que la inmobiliaria toma el mandato, *antes* de (o al) publicar el aviso. |
| **Qué estimamos** | Un **precio sugerido de publicación** (y, como productos derivados útiles: intervalo de confianza / rango razonable, y desvío vs. el precio pedido por el dueño). |
| **Variable objetivo (histórica)** | **USD por m² de la tasación de la inmobiliaria.** El precio publicado es parte del sesgo que queremos corregir; el de cierre es escaso y llega después, así que se usa para evaluar y no para entrenar. |
| **Momento de predicción** | En el instante de la captación (features conocidas *antes* de publicar y *antes* de saber si se vende). |
| **Ventana de tiempo** | Comparables del mismo barrio y tipología en los **6 meses anteriores** al mes de la captación. Alcance geográfico fijo: **CABA**. |

Tipo de problema de ML (hipótesis de modelado, no decisión final): **regresión** sobre precio (o log-precio / USD por m²), eventualmente con salida de intervalo.

---

## 3. El costo de equivocarse

| Error | Impacto de negocio | Por qué duele |
| --- | --- | --- |
| **Sobreprecio** (sugerimos demasiado alto) | Aviso estancado, pocas consultas de calidad, dueño frustrado, inmobiliaria culpa al portal | Conecta directo con el churn de inmobiliarias clientes |
| **Subprecio** (sugerimos demasiado bajo) | Venta rápida pero con dinero dejado en la mesa; dueño percibe mal asesoramiento | Daña la reputación del CRM como herramienta de tasación |

**Qué error priorizamos evitar primero:** el **sobreprecio sistemático** en barrios líquidos (mucho inventario), porque alimenta el relato “el portal no convierte”. El subprecio se controla con un rango (piso-techo) y con la comparación vs. pedido del dueño.

**Cómo vamos a medir si funciona** (propuesta Entrega 0; se formaliza en v2):

1. **Error de estimación** vs. precio de publicación / tasación histórica: MAE, MAPE, mediana del |error|%, y error por barrio y tipología.
2. **Calibración del rango:** % de captaciones donde el precio finalmente publicado (o el de cierre) cae dentro del intervalo sugerido.
3. **Señal de negocio (cuando haya operaciones):** correlación entre “precio publicado cercano a la sugerencia” y tiempo hasta reserva/cierre (sin usarlo como feature de entrenamiento con leakage).

---

## 4. Hipótesis

En lenguaje de negocio, creemos que el precio razonable de publicación en CABA se explica sobre todo por:

1. **Ubicación fina** (barrio / microzona) y tipología (departamento, PH, casa).
2. **Escala del inmueble:** m² totales y cubiertos, ambientes, baños, cochera.
3. **Estado y amenities** que hoy viven sobre todo en el **texto** (título y descripción): luminosidad, refacción, amenities del edificio, “a estrenar”, vista, etc.
4. **Momento de mercado:** el mismo depto no vale lo mismo en un mes con crédito hipotecario activo que en uno sin crédito.
5. **Sesgo del dueño:** el precio pedido suele estar por encima del de mercado; la tasación de la inmobiliaria corrige, pero con ruido entre asesores.

Del texto esperamos recuperar atributos que no están en columnas estructuradas (amenities, estado de conservación, “apto crédito”, orientación) y que deberían mejorar el modelo en la Entrega 3 (NLP).

---

## 5. Datos que no pueden usar (evitar leakage)

Al momento de **sugerir el precio de captación**, **no** podemos usar nada que solo exista *después* de publicar o de operar esa misma unidad:

| Dato prohibido en features | Por qué sería trampa |
| --- | --- |
| Precio de cierre de **esa** operación | Todavía no ocurrió |
| Cantidad de consultas / favoritos / visitas de **ese** aviso | Son consecuencia del precio publicado |
| Cambios de precio posteriores en el historial de **ese** aviso | Ajustes *después* de nuestra sugerencia |
| “Días en cartel” o fecha de baja del aviso | Outcome, no input |
| Tasación hecha *después* de ver el desempeño del aviso | Contamina la etiqueta |

Sí podemos usar, con cuidado temporal:

- historial de **otros** avisos/captaciones ya cerrados o publicados *antes* de la fecha de la captación actual;
- agregados de barrio calculados solo con información disponible hasta esa fecha (point-in-time).

---

## 6. Qué datos necesitan (requisito de la capa Gold)

Fuentes del paquete que planeamos usar y el grano que pedimos en Gold:

| Fuente | Qué necesitamos | Grano en Gold |
| --- | --- | --- |
| **Catálogo de avisos** (+ sistema anterior, si aporta CABA) | Precio publicado, tipología, operación venta, ubicación CABA, superficies, ambientes, título/descripción, fechas | 1 fila por aviso (recortado CABA · Venta) |
| **Captaciones** | Precio pedido por el dueño, tasación inmobiliaria, tipo de contrato, vínculo a inmueble/aviso/inmobiliaria | 1 fila por captación |
| **Historial de publicación** | Altas/bajas y cambios de precio (para estudiar ajustes, no como feature del mismo aviso) | 1 fila por evento de historial |
| **Visitas, reservas y operaciones** | Precio de cierre y fechas de etapas (etiqueta / evaluación de negocio) | 1 fila por operación (o por pipeline de venta) |
| **Inmobiliarias** | Contexto del asesor/plan (opcional, para sesgos entre inmobiliarias) | 1 fila por inmobiliaria / asesor |
| **Documentos internos** (Entrega 4) | Manual de tasación y protocolos → RAG | Fragmentos + embeddings |

**Fuentes que probablemente no prioricamos** para esta situación: campañas de marketing, navegación genérica de usuarios, red NEA, plan de obras NEA, emprendimientos en pozo (salvo que aparezca solapamiento con captaciones de unidades terminadas en CABA).

### Fuentes externas opcionales (enriquecimiento geoespacial para Silver / Gold)

Para enriquecer la tasación en CABA más allá de los atributos intrínsecos del inmueble, se prevé incorporar las siguientes fuentes públicas gratuitas vía API / Open Data del Gobierno de la Ciudad (BA Data):

| Fuente Externa | Endpoint / Acceso | Datos que aporta | Feature a derivar en Gold |
| --- | --- | --- | --- |
| **Bocas y Estaciones de Subte** | API CKAN GCBA (`subte-estaciones` / `bocas-de-subte`) en GeoJSON/CSV | Coordenadas precisas (`lat`/`lon`) de cada boca y estación por línea | Distancia mínima (metros) a la estación más cercana y cantidad de bocas en radio caminable (< 500m). |
| **Espacios Verdes Públicos** | API CKAN GCBA / Catastro (`espacios-verdes`) en GeoJSON/SHP | Ubicación, tipo (parque, plaza) y superficie en m² de áreas verdes | Distancia a parque de gran escala (> 10.000 m²) y superficie verde disponible en radio de 400m. |
| **Mapa del Delito de la Ciudad** | Portal BA Data (`delitos`) en CSV/GeoJSON georreferenciado | Registro de delitos por tipo, comuna y coordenadas | Tasa o índice de siniestralidad zonal previo a la fecha de captación (cálculo point-in-time). |

**Tabla Gold objetivo (borrador):** `gold_captaciones_pricing_caba` - una fila por captación con features del inmueble + comparables agregados de barrio + etiquetas (`precio_pedido_dueno`, `tasacion_inmobiliaria`, `precio_publicacion`, `precio_cierre` si existe) y marcas temporales para splits point-in-time.

---

## 7. Cinco preguntas de la gerencia

1. Si mañana captamos un 3 ambientes en Palermo de 75 m², **¿qué precio de publicación deberíamos sugerir** y con qué rango?
2. Cuando el dueño pide un 20% por encima de nuestra tasación, **¿en qué barrios conviene negociar el precio antes de publicar** y en cuáles el mercado igual absorbe?
3. **¿Cuánto se desvía** históricamente el precio pedido por el dueño respecto del precio de cierre en CABA, por barrio y tipología?
4. Si bajamos el precio sugerido un 5% respecto del pedido del dueño, **¿esperamos acortar el tiempo hasta la primera reserva**?
5. Cuando cambia el "tiempo de paciencia" del cliente, ¿cuánto variaría el precio para venderlo en ese periodo al inmueble?

---

## Diagrama de flujo

Ver [`docs/diagrama_flujo.md`](docs/diagrama_flujo.md).

---

## Notas / pendientes para actualizar la ficha

- [x] Esquema de captaciones: `id_captacion`, `id_aviso`, `fecha_captacion` (DD/MM/AAAA), `precio_pedido_dueno`, `tasacion`, `moneda` (USD), `tipo_contrato`. Las 476.175 unen con el catálogo.
- [x] Ventana de comparables: 6 meses, con resolución mensual.
- [x] Etiqueta primaria: `usd_m2_tasacion`. Publicación y cierre quedan para evaluar.
- [x] Patrón de ingeniería: Audit-Write-Audit-Publish (Konieczny, cap. 9). Ver [`docs/memoria_tecnica.md`](docs/memoria_tecnica.md) y [`docs/contrato_gold.md`](docs/contrato_gold.md).
- [ ] Responder issues de la cátedra y versionar cambios acá.
