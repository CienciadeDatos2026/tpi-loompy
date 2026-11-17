# Laboratorio integrador · Ciencia de Datos 2026

## Proyecto completo de data

Desde ahora y hasta el cierre de la materia, cada equipo construye un proyecto completo de datos. A partir del dataset original del lab 1 y lab 2, complementando con un paquete de fuentes dispersas, pasaran por ingenieria de datos, feature engineering, aplicar RAG y/o Text-To-SQL a un agente que responde y actúa sobre una situación de negocio real.

**Hasta ahora (laboratorios 1 y 2)**

- Adquirieron los conocimientos fundamentales para trabajar con Python y datos.
- Incorporaron nociones de limpieza de datos y análisis exploratorio.
- Aprendieron los fundamentos para comunicar un mensaje con datos por medio de visualizaciones.

**Ahora**

Integramos lo que vamos a ver en las próximas unidades en un proyecto de Ingeniería de Datos, Machine Learning, AI y Agents.

- Todos los equipos trabajan sobre las mismas fuentes de datos, dispersas y de distinto tipo.
- Cada equipo recibe un problema real de un área de la organización y lo acompaña de punta a punta.
- Cada equipo selecciona que precisa del paquete de datos fuentes para su situación particular
- Son seis entregas incrementales, y cada una se construye sobre la anterior. 
- No necesariamente deben entregar cada parte en las fechas estipuladas, pero las fechas de entregas incrmeentales corresponden a puntos de control y tutorías.
- Al terminar, cada equipo tiene en GitHub un proyecto completo y versionado para su portfolio.

![Mapa del proyecto: del dato a la decisión, en seis entregas](img/mapa_laboratorio.png)

---

## La organización

Ustedes son el nuevo equipo de datos de un portal inmobiliario (Properati) que además ofrece un CRM a las inmobiliarias que publican en él.

- **Como portal**, los compradores buscan propiedades, las guardan en favoritos y consultan. Se pueden publicar distintos tipos de propiedades, en alquier o venta, en diferentes ubicaciones. Lo pueden publicar inmobiliarias o dueños directos.
- **Como CRM**, las inmobiliarias clientes gestionan ahí sus consultas, visitas, reservas y ventas, y pagan una suscripción mensual por publicar y por usar el sistema.

### Por qué se armó el equipo de datos

El portal está perdiendo inmobiliarias clientes. Se quejan de que las consultas que reciben no terminan en ventas y de que el catálogo está lleno de avisos duplicados y desactualizados. Al mismo tiempo, el crédito hipotecario volvió a crecer, cambió quién compra y dónde, y la dirección quiere expandirse al NEA.

Los datos para entender todo esto existen, pero están dispersos en sistemas que nunca se integraron. Para peor, a mediados de 2026 el portal migró de plataforma y parte de los avisos quedó en el sistema anterior. Integrar todo eso es la primera tarea del equipo.

### Los actores y lo que les interesa

| Actor | Qué le interesa |
| --- | --- |
| Dirección del portal | Que las inmobiliarias sigan pagando la suscripción, y crecer hacia nuevas zonas |
| Inmobiliarias clientes | Recibir consultas que terminen en ventas y vender rápido |
| Compradores | Encontrar rápido lo que buscan y confiar en los avisos |
| Propietarios | Vender al mejor precio y en poco tiempo |
| Desarrolladoras | Vender las unidades de sus emprendimientos antes de terminar la obra |

Algunas situaciones son decisiones internas del portal. Otras son herramientas que el portal quiere ofrecerles a sus inmobiliarias clientes: antes de venderlas, tienen que demostrar que sirven.

> **Caso ficticio.** El catálogo de avisos se basa en el dataset público de Properati. Los sistemas internos, las inmobiliarias, las personas, las consultas y los reclamos son agregados para este laboratorio.

---

## Los datos

Todos los equipos reciben el mismo paquete de fuentes, y cada uno usa las que necesita su situación. Los datos llegan como llegarían en una organización real: dispersos, en distintos formatos y con problemas de calidad que van a tener que encontrar y resolver.

| Fuente | Qué contiene | Formato |
| --- | --- | --- |
| Catálogo de avisos | Avisos de venta y alquiler de todo el país: ubicación, superficie, ambientes, precio, título y descripción. Son casi un millón de filas. | CSV de unos 900 MB |
| Avisos del sistema anterior | Avisos que se cargaron en la plataforma vieja durante la migración | CSV con otro esquema |
| Red regional del NEA | Avisos de una red de inmobiliarias de Resistencia y Corrientes, integrada en 2026 | Excel, una hoja por ciudad |
| Historial de publicación | Altas, bajas y cambios de precio de cada aviso | CSV |
| Inmobiliarias | Inmobiliarias clientes, plan de suscripción, fecha de alta y de baja, y sus asesores | Base de datos SQL |
| Captaciones | Precio que pide el dueño, tasación de la inmobiliaria y tipo de contrato | Base de datos SQL |
| Usuarios | Fecha de alta, región y canal por el que llegaron | CSV |
| Navegación | Muestra de sesiones: vistas, favoritos, contactos y búsquedas escritas | JSON, un archivo por mes |
| Consultas | Texto de la consulta, canal y sector al que se derivó | CSV, un archivo por mes |
| Visitas, reservas y operaciones | Etapas del proceso de venta, forma de pago y precio de cierre | Base de datos SQL |
| Reclamos | Reclamos de las inmobiliarias clientes, con su texto | CSV |
| Campañas | Campañas con fecha y gasto por canal | CSV |
| Emprendimientos en pozo | Avance mensual de obra, fechas de entrega, ventas y comunicados de obra | CSV y textos |
| Plan de obras del NEA | Obras urbanas planificadas por zona y fecha | CSV |
| Documentos internos | Políticas, protocolos y manual de tasación. Se publican con la entrega 4. | PDF y Markdown |

**Cómo se distribuye.** Tendran disponible en un repo el paquete de datos, junto con un archivo `LEEME.md` que describe cada fuente en palabras del negocio. No hay diccionario de columnas, por lo que descubrir y documentar el esquema es parte de la entrega. 

**El volumen es parte del desafío.** El catálogo no entra cómodo en memoria con pandas en Colab. Van a tener que leerlo por partes/chunks o consultarlo con DuckDB.

**Fuentes externas.** Existen situaciones donde se pueden agregar mas datos, desde una fuente externa, que se consigue por API, por descarga de datos abiertos o por scraping. Cada situación indica la suya y es un opcional de agregado o si consideran necesario para cumplir el objetivo de su lab.

---

## Situaciones y equipos

Cada situación cuenta el pedido de alguien de la organización, o actores relacionados, en sus palabras. No dice qué técnica usar, es su tarea traducir el pedido a un problema de datos. Cada equipo recibe por su canal el detalle completo de su situación.

Las situaciones se asignaron por sorteo

| Equipo | Situación | Área | Alcance |
| --- | --- | --- | --- |
| 1 · loompy | 1. Precio a sugerir al captar | Tasaciones | CABA |
| 2 · small-table | 7. Reclamos urgentes de inmobiliarias | Atención al cliente | Todo el país |
| 3 · datOSS | 3. Unidades en pozo | Desarrollos | CABA, Rosario y Córdoba |
| 4 · Null-Hunters | 4. Qué consultas atender primero | Comercial | Una inmobiliaria cliente de CABA |
| 5 · kubo | 10. Demanda por zona | Dirección | Todo el país por región; CABA por barrio |
| 6 · datatouile | 5. Campañas por tipo de comprador | Marketing | Todo el país |
| 7 · Kung Fu Pandas| 8. Qué avisos mostrar a cada comprador | Producto | Todo el país |
| 8 · DataLeak | 11. Expansión al NEA | Dirección | Chaco y Corrientes, comparados con Tucumán, Salta y Posadas |
| 9 · ODD | 9. Avisos a unificar o corregir | Calidad del catálogo | Todo el país |
| 10 · SELECT* | 6. A qué sector derivar | Atención al cliente | Todo el país |
| 11 · Ensaladata | 2. Avisos que no rinden | Tasaciones | AMBA |

El alcance define qué recorte del catálogo y de las demás fuentes llega a su capa Gold. Por eso los pipelines de los equipos no van a ser iguales.

---

## Entregas y calendario

Son seis entregas, y cada una se construye sobre la anterior. La consigna detallada y la rúbrica de cada entrega se publican en su lanzamiento. Cada entrega se marca en el repositorio como una versión, de `v0` a `v5`.

| Entrega | Qué se hace | Lanzamiento | Entrega | Cómo se presenta |
| --- | --- | --- | --- | --- |
| 0 · Pre-entrega | Analizar la situación, formular el problema y explicar qué van a hacer con los datos | Martes 20/10 y 27/10| 27/10 | Ficha en el repositorio |
| 1 · Ingeniería de datos | Arquitectura medallion con capas Bronze, Silver y Gold, controles de calidad y justificación de arquitectura | Martes 13/10 | Martes 03/11 | Repositorio y memoria técnica |
| 2 · Feature engineering y ML | Variables tabulares y agregadas, línea base, bitácora de experimentos y modelos | Martes 03/11 | Martes 10/11 | Repositorio y bitácora |
| 3 · NLP | El texto como fuente de variables: cuánto mejora su modelo | Martes 10/11 | Domingo 22/11 | Repositorio y video demo de 3 a 5 minutos |
| 4 · Text-to-SQL y RAG | Responder preguntas sobre su Gold con Text-to-SQL y sobre los documentos internos con RAG | Martes 10/11 | Domingo 29/11 | Repositorio y video demo de 3 a 5 minutos |
| 5 · Agentes | Un agente que ante una pregunta o un evento decide qué herramienta usar y responde o actúa | 17/11 | Martes 24/11 | Exposición  |

Se hara una sola presentacion del lab completo el 1/12 como cierre de la asignatura, las fechas de entregas parciales son puntos de control no fechas de entrega cerradas.

### Qué incluye cada entrega

**0 · Pre-entrega.** Sin código. Formulan el problema y definen qué datos necesitan. El detalle está más abajo.

**1 · Ingeniería de datos.**
- **Bronze:** ingesta de las fuentes tal como llegan.
- **Silver:** datos limpios, tipados y unificados, con un esquema común para los avisos de las tres fuentes.
- **Gold:** las tablas que pide su situación, con el recorte de su alcance.
- Al menos tres controles de calidad automáticos.
- Un contrato de datos de su Gold: esquema, significado de cada campo y garantías.
- Un pipeline que corre completo con un solo comando.
- La justificación de la arquitectura: dónde vive cada capa, y qué cambiaría con 100 veces más datos.

**2 · Feature engineering y ML.**
- Variables tabulares y agregadas, con recetas del libro de Galli.
- Una línea base simple medida antes de cualquier mejora.
- Una bitácora de experimentos: cada cambio es una hipótesis medida contra la línea base, incluido al menos un resultado negativo explicado.
- Dos familias de modelos comparadas, y un análisis de errores.

**3 · NLP.** Suman variables de texto a su modelo (limpieza, TF-IDF, embeddings) y miden cuánto aporta el texto frente al modelo sin texto.

**4 · Text-to-SQL y RAG.**
- **Text-to-SQL:** responder en lenguaje natural preguntas sobre su Gold.
- **RAG:** los documentos internos se publican el 10/11 y entran a su medallion como una fuente más (texto en Silver, fragmentos y embeddings en Gold). Sobre eso arman un RAG que responde citando la fuente.
- Cada herramienta se evalúa por separado, con su propio set de preguntas.

**5 · Agentes.** Un agente que, ante una pregunta de la gerencia o ante un evento (un horario, un dato nuevo), decide qué herramienta usar (Text-to-SQL, RAG o su modelo) y responde o ejecuta una acción. Por ejemplo, crear una tarea o una alerta, con aprobación humana cuando la acción tiene consecuencias. Las acciones son simuladas: se escriben en una tabla o en un archivo.

Se ira subiendo al repo de template la expansion de consigna completa por cada entrega

---

## Entrega 0 · Pre-entrega

La entrega es armar la ficha o repo, no lleva código, se hace un control por discord. Se hace antes de recibir los datos, con la descripción de las fuentes de esta consigna. Es la base de todo lo que sigue: el resto del proyecto se construye a partir de lo que definan acá.

Cada equipo sube a su repositorio un archivo `ficha.md` que responda:

1. **El problema en sus palabras.** Qué decisión quiere tomar quien lo pide, cada cuánto, y qué pasa hoy cuando la toma sin datos.
2. **El problema como problema de datos:**
    - sobre qué entidad trabajan (un aviso, una consulta, un usuario, un barrio…);
    - qué quieren predecir, estimar o descubrir;
    - en qué momento se hace esa predicción y con qué ventana de tiempo.
3. **El costo de equivocarse.** Qué error es peor para el negocio y, a partir de eso, cómo van a medir si su solución funciona.
4. **Hipótesis.** Qué creen que explica el resultado, en lenguaje de negocio. Incluyan qué información esperan encontrar en los textos.
5. **Datos que no pueden usar.** Qué datos se conocen recién después del momento de la predicción, y por qué usarlos sería hacer trampa sin darse cuenta.
6. **Qué datos necesitan.** Qué fuentes del paquete van a usar, qué información necesitan de cada una y con qué nivel de detalle (una fila por qué cosa). Esto va a ser el requisito de su capa Gold.
7. **Cinco preguntas de la gerencia.** Preguntas que quien pide la situación le haría a un asistente. Escríbanlas como preguntas de negocio, sin pensar todavía en cómo se responden.

Además, un diagrama simple del flujo de datos: de qué fuentes parten y a qué respuesta quieren llegar. Pueden usar draw.io o Excalidraw.

La ficha es un documento vivo. La cátedra devuelve observaciones por issue de GitHub, y al comienzo de cada entrega la actualizan con lo que aprendieron.

---

## Cómo trabajamos

**Repositorio.** Cada equipo trabaja en un repositorio dentro de la organización de GitHub de la materia. Cada entrega se marca como una versión (`v0` a `v5`), así queda visible cómo creció el proyecto.

**Herramientas.** Python y pandas, DuckDB, dbt, scikit-learn, Feature-engine, spaCy, LangChain o LlamaIndex, y una base vectorial como ChromaDB o FAISS. Todo corre en Colab o en sus computadoras, sin costo. Para la IA generativa se usan modelos gratuitos o locales.

**Reglas**

- Se trabaja con los datos del paquete y las fuentes externas indicadas. No se aceptan datasets de Kaggle ni los ejemplos de la bibliografía.
- Pueden usar asistentes de IA, pero cada entrega declara en qué los usaron y qué verificaron por su cuenta, que practica o metodo siguieron para usar IA.
- Las decisiones se justifican: qué eligieron, por qué, y qué alternativas descartaron.
- En las presentaciones responde cualquier integrante, elegido por la cátedra.

---

## Dudas y consultas

Todas las consultas sobre el laboratorio (la situación, los datos, la estructura de los entregables, dudas técnicas) se canalizan por **Discord**, en el canal correspondiente a su equipo.
