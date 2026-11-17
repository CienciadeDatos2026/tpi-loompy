# Memoria técnica · Ingeniería de datos

**Equipo:** Loompy · Precio a sugerir al captar · CABA

## Dónde vive cada capa

Todo corre en la máquina del equipo. No hay warehouse.

| Capa | Dónde | Qué es |
| --- | --- | --- |
| Raw | `data/0-raw/` | El paquete de la cátedra, más el cache de subte, espacios verdes, delitos y tipo de cambio |
| Bronze | `data/1-bronze/*.parquet` | Las fuentes tal como llegan, ya en parquet para no releer el CSV de 900 MB |
| Silver | `data/2-silver/avisos.parquet` | Avisos del catálogo, del feed y de la red NEA en un esquema común, con precios en USD cuando se pudo |
| Cuarentena | `data/2-silver/cuarentena/` | Captaciones de CABA que no pasan la auditoría de filas, con el motivo |
| Staging | `data/3-gold/_staging/` | Gold escrito pero todavía no visible |
| Publicado | `data/3-gold/publicado/` | Lo único que leen el modelo, el SQL y Streamlit |

El comando único es `python -m src.pipeline`.

## Por qué DuckDB y no dbt

El patrón que tenemos que mostrar es una compuerta: auditar, escribir en un lugar que nadie lee, volver a auditar y recién ahí publicar. Eso es orquestación. DuckDB lee el CSV grande, el SQLite y el parquet sin pasarlos por pandas. dbt materializaría el modelo y después habría que envolverlo en Python para no publicarlo si el test falla. Sumaba una segunda herramienta que la consigna no exige.

## El patrón

Audit-Write-Audit-Publish, capítulo 9 de Konieczny.

1. Cada captación en alcance se audita. Fecha ilegible, superficie imposible, cubierta mayor que la total, tasación vacía, moneda que no es USD, barrio vacío o USD/m² fuera del percentil 1–99 van a cuarentena.
2. Las que pasan se escriben en staging, con comparables, subte, verde y delito.
3. Se audita el conjunto: cero `id_captacion` duplicados, cero filas fuera de CABA, tipología dentro del alcance, tasa de nulos de la etiqueta bajo 2%, tasa de avisos repetidos (mismo barrio, tipología, superficie, precio y título en el mes) bajo 45%, y al menos 1.000 filas.
4. Si pasa, se reemplaza `publicado`. Si no, el publicado anterior sigue vigente.

La tasa de duplicados se mide antes de quedarnos con una sola copia. Los comparables se arman con el conjunto ya deduplicado, para que un aviso repetido no pese dos veces en la mediana.

## Qué entra y qué no

Entran catálogo, feed de inmobiliarias, red NEA (para el esquema común; el Gold la deja afuera por geografía), historial, y del CRM captaciones, publicaciones, inmobiliarias, reservas y operaciones.

No entran campañas, usuarios, navegación, consultas, reclamos, emprendimientos ni el plan de obras del NEA. No cambian el precio de una captación en CABA en el momento de captar.

## Corrida de referencia

La publicación que queda en `data/3-gold/publicado` dejó 74.804 captaciones. Otras 29.250 de CABA fueron a cuarentena, sobre todo por superficie inutilizable, tasación vacía o barrio vacío. El mercado deduplicado tiene 95.761 avisos y la tasa de repetidos, medida antes de deduplicar, fue 12,6%. Los umbrales de tasación de esa corrida quedaron en 950–5.731 USD/m².

En el catálogo la columna llamada `lat` trae la longitud (valores cerca de -58) y `lon` la latitud. Silver y Gold las vuelven a ordenar cuando `lat < -50` y `lon > -50`. Las estaciones y los parques ya venían bien, así que la distancia queda en metros caminables y no en miles de kilómetros.

El índice de delito usa el CSV abierto de 2025: el de 2026 no estaba publicado. Para una captación de 2026 la ventana de seis meses solo suma los meses de 2025 que entran. Diez nombres de aviso (Abasto, Barrio Norte, Once, Congreso, Tribunales, Microcentro, Parque Centenario, Pompeya, Catalinas, Distrito Audiovisual) no están en el mapa oficial de barrios y el índice queda vacío.

## Etiqueta

El modelo predice la tasación de la inmobiliaria en USD/m². El precio publicado es parte del problema que el portal quiere corregir. El precio de cierre es escaso y llega después: queda en `gold_desenlace` para evaluar y para las preguntas de gerencia.

## Con 100 veces más datos

El patrón no cambia: nadie lee un Gold que no pasó la segunda auditoría. Cambian el motor y el grano físico.

- El catálogo pasaría de un parquet a particiones por mes y provincia. CABA se procesa sin tocar el resto del país.
- La compuerta se corre por partición y el publicado es un manifest, no una carpeta que se reescribe entera.
- Las distancias a subte y parques salen de un índice espacial, no de un BallTree en el proceso.
- El entrenamiento y la app dejan de vivir en el mismo comando: la app lee el modelo ya ajustado.
- El tipo de cambio y los delitos se ingieren incrementalmente. Hoy el BCRA se baja por mes y se cachea porque el volumen entra en una corrida.
