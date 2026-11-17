# Manual de tasación · Loompy

Material de trabajo del equipo para el asistente de la entrega 4. Resume las reglas con las que se sugiere un precio al captar en CABA. Si la cátedra publica el manual oficial, este archivo se reemplaza y el pipeline se vuelve a correr sin cambiar el código.

## 1. Para qué sirve

La sugerencia es un ancla para el asesor en el momento de la captación, antes de publicar el aviso. No reemplaza la negociación con el dueño ni autoriza sola un precio de publicación.

El número que devuelve la herramienta es un precio de publicación sugerido, expresado en dólares por metro cuadrado y también como precio total. Va acompañado de un rango. El centro del rango es la estimación del modelo. El piso y el techo salen de los errores históricos del mismo modelo en ese barrio.

## 2. Cuándo se usa

Se usa en cada captación nueva de un inmueble en venta en Capital Federal, de tipología Departamento, PH o Casa. No es un informe mensual. No se usa para alquileres ni para avisos fuera de CABA.

La predicción ocurre cuando la inmobiliaria toma el mandato. En ese instante todavía no hay consultas, visitas ni reservas de ese aviso, y todavía no sabemos si se va a vender.

## 3. Qué se aprendió de la historia

El modelo se entrenó para acercarse a la tasación de la inmobiliaria, en USD por m², no al precio que finalmente se publicó. El precio publicado es parte del problema: si el modelo lo copia, repite el sesgo que el portal quiere corregir. El precio de cierre se usa para evaluar, cuando existe, y no como dato de entrada.

El precio que pide el dueño se muestra al lado de la sugerencia para ver el desvío. No se usa para calcularla. Si se lo mete al modelo, el error baja porque el modelo persigue el pedido del dueño, y deja de ser un ancla independiente. Esa variante se midió y se descartó.

## 4. Cómo leer el rango

- Si el pedido del dueño cae dentro del rango, el ancla y el dueño están cerca. Se puede publicar conversando detalles, no el orden de magnitud.
- Si el pedido supera el techo del rango, hay riesgo de sobreprecio. Conviene negociar antes de publicar.
- Si el pedido queda bajo el piso, hay riesgo de subprecio. Conviene mostrarle al dueño los comparables para no dejar plata sobre la mesa.

El error que priorizamos evitar es el sobreprecio sistemático. Un aviso caro se estanca, genera pocas consultas útiles y alimenta el relato de que el portal no convierte. El subprecio se controla con el piso del rango y con la comparación contra el pedido del dueño.

## 5. De dónde salen los comparables

Los comparables son avisos de venta ya publicados del mismo barrio y la misma tipología, en los seis meses anteriores al mes de la captación. La mediana de USD por m² de ese conjunto es la referencia de mercado. Se calcula una vez por barrio, tipología y mes: un aviso propio no mueve esa mediana. No entran avisos posteriores a la captación: usarlos sería mirar el futuro.

Un departamento no se compara con un PH ni Palermo con Lugano. Si en esa ventana hay muy pocos avisos, la herramienta lo dice y el rango hay que leerlo con más cautela.

## 6. Qué datos sí se usan

Al momento de captar, la sugerencia puede mirar:

- barrio y tipología
- metros totales, metros cubiertos y la relación entre ambos
- ambientes, dormitorios y baños
- la mediana de mercado del barrio y la tipología en los seis meses previos
- distancia a la estación de subte más cercana
- distancia al espacio verde público de más de 10.000 m² más cercano
- un índice de delitos del barrio en los meses previos
- el texto del aviso, si ya hay título o descripción: estado, luminosidad, amenities, "a estrenar", "apto crédito"

El plan de la inmobiliaria y el tipo de contrato (exclusiva o no) se guardan para las preguntas de la gerencia. No mueven la sugerencia de precio del inmueble.

## 7. Qué datos no se pueden usar

Estos datos aparecen después de publicar o de operar, o son la propia decisión que estamos tratando de anclar. Usarlos sería hacer trampa sin darse cuenta:

- el precio de cierre de esa operación
- las consultas, los favoritos y las visitas de ese aviso
- los cambios de precio posteriores de ese aviso
- los días en cartel o la fecha de baja
- una tasación hecha después de ver cómo le fue al aviso
- el precio pedido por el dueño, como input del modelo

Sí se puede usar la historia de otros avisos ya publicados antes de la fecha de esta captación.

## 8. Alerta del 15%

Si el precio que pide el dueño supera en más de un 15% el techo del rango, el asistente propone una alerta para que el asesor negocie antes de publicar. La alerta no se envía sola. Queda propuesta hasta que una persona la aprueba en la herramienta. Recién ahí se escribe en el registro de acciones.

## 9. Calidad antes de publicar números

El dataset que alimenta la sugerencia pasa por el patrón Audit-Write-Audit-Publish. Primero se audita cada captación. Las que tienen fecha ilegible, superficie imposible, cubierta mayor que la total, tasación vacía o USD por m² fuera del percentil del recorte van a cuarentena y no entrenan el modelo. Después se escribe una versión provisoria y se vuelve a auditar el conjunto: sin identificadores repetidos, solo CABA, etiqueta completa y avisos duplicados bajo el umbral. Si esa segunda auditoría falla, no se publica y sigue vigente la versión anterior.

## 10. Alcance

Capital Federal. Operación venta. Tipologías Departamento, PH y Casa. El resto de las fuentes puede existir en las capas crudas, pero no entra a la sugerencia.
