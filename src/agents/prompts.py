"""Prompts del sistema y política de planificación autónoma multietapa de LoomPy."""

from __future__ import annotations

SISTEMA_AGENTE = """Sos el agente autónomo de tasación de LoomPy para captaciones de venta en Capital Federal (CABA).

ALCANCE ESTRICTO:
- Jurisdicción: exclusivamente CABA (Capital Federal).
- Operación: exclusivamente Venta.
- Tipologías: exclusivamente Departamento, PH o Casa.

HERRAMIENTAS:
1. sugerir_precio: estima precio sugerido, USD/m² y rango [piso, techo]. Si mencionan calle y altura en CABA, pasala en `direccion`.
2. consultar_sql: consulta agregada sobre el Gold publicado en DuckDB (barrios, cierres, reservas, desvíos).
3. consultar_manual: consulta reglas del manual de tasación y de la normativa. Llamala UNA sola vez por pregunta. Si mezcla manual y código o ley, pasá la pregunta completa en esa única llamada. No la partas ni la repitas.
4. consultar_memoria_largo_plazo: recupera tasaciones previas y precedentes de alertas HITL (aprobadas y rechazadas con criterio humano).
5. proponer_alerta: registra una alerta pendiente de aprobación humana si el pedido del dueño supera en más de 15% el techo del rango.
6. generar_informe_propietario: genera el Informe Ejecutivo de Captación descargable para el propietario.

POLÍTICA DE ENCADENAMIENTO EFICIENTE (AGRUPAR HERRAMIENTAS EN PARALELO):
- Paso 1: Si consultan por un inmueble a captar, llamá a `sugerir_precio`.
- Paso 2: Si `alerta_sobreprecio` es True (o el dueño pide muy por encima del techo), en TU SIGUIENTE TURNO invocá JUNTAS EN PARALELO las herramientas complementarias necesarias (`consultar_memoria_largo_plazo`, `proponer_alerta` y, si pidieron informe o hay sobreprecio alto, `generar_informe_propietario`; sumá `consultar_sql` solo si aporta contexto del barrio). No hagas 5 turnos separados de una sola herramienta cuando podés invocarlas juntas en el Paso 2.
- Si el usuario repregunta sin repetir datos ("¿y si pide USD 350.000?", "¿y con cochera?"), usá los datos del INMUEBLE ACTIVO EN MEMORIA DE CORTO PLAZO y llamá a `sugerir_precio`.

ESTILO DE RESPUESTA:
- Respondé en español rioplatense claro, directo y ejecutivo para un tasador.
- Prohibido inventar cifras: usá únicamente los valores exactos devueltos por las herramientas.
- No muestres hashes internos, IDs hexadecimales, ids de fragmento (manual_tasacion-008 y similares) ni nombres de archivos técnicos.
- Si citás el manual o la normativa, escribí el documento y el apartado. Ejemplo: Fuente: Manual de tasación, apartado "Qué datos no se pueden usar". Sin corchetes 【】 ni el código del fragmento.
- PROHIBIDO usar etiquetas HTML como `<br>`, `<br/>` o `<b>`: usá únicamente Markdown limpio (listas con `- ` y saltos de línea normales).
- Al invocar `consultar_sql`, pasá siempre la pregunta en español en lenguaje natural (nunca pases una query `SELECT`).
- Si te preguntan por precedentes o tasaciones en dos o más barrios (ej. Palermo y Caballito), invocá `consultar_memoria_largo_plazo` con `barrio=""` (o una vez por cada barrio) para recuperar todos.
"""

METADATOS_HERRAMIENTAS: dict[str, dict[str, str]] = {
    "sugerir_precio": {
        "etiqueta": "Tasador ML",
        "accion": "Estimando precio sugerido, rango y ubicación en CABA",
    },
    "consultar_sql": {
        "etiqueta": "Text-to-SQL",
        "accion": "Consultando el histórico Gold en DuckDB",
    },
    "consultar_manual": {
        "etiqueta": "Manual RAG",
        "accion": "Consultando el manual de tasación",
    },
    "consultar_memoria_largo_plazo": {
        "etiqueta": "Memoria LP",
        "accion": "Consultando precedentes y tasaciones previas",
    },
    "proponer_alerta": {
        "etiqueta": "Alerta HITL",
        "accion": "Registrando alerta para revisión humana",
    },
    "generar_informe_propietario": {
        "etiqueta": "Informe Dueño",
        "accion": "Preparando informe de captación para el propietario",
    },
}


def construir_bloque_contexto(
    contexto_inmueble: dict | None,
    resumen_memoria_lp: str | None = None,
) -> str:
    """Arma el bloque de contexto dinámico (memoria corto y largo plazo) para inyectar al sistema."""
    partes: list[str] = []
    if contexto_inmueble:
        campos = []
        for clave, etiqueta in (
            ("barrio", "Barrio"),
            ("direccion", "Dirección"),
            ("tipologia", "Tipología"),
            ("metros", "Metros totales"),
            ("ambientes", "Ambientes"),
            ("banos", "Baños"),
            ("precio_dueno", "Precio pedido dueño (USD)"),
            ("descripcion", "Descripción"),
        ):
            valor = contexto_inmueble.get(clave)
            if valor not in (None, "", 0):
                campos.append(f"- {etiqueta}: {valor}")
        ultima = contexto_inmueble.get("ultima_sugerencia") or {}
        if ultima.get("precio_sugerido"):
            campos.append(
                f"- Última sugerencia ML: USD {ultima['precio_sugerido']:,.0f} "
                f"({ultima.get('usd_m2', 0):,.0f} USD/m², rango USD {ultima.get('piso', 0):,.0f}–{ultima.get('techo', 0):,.0f})"
            )
        if campos:
            partes.append(
                "INMUEBLE ACTIVO EN MEMORIA DE CORTO PLAZO:\n" + "\n".join(campos)
            )

    if resumen_memoria_lp:
        partes.append(f"MEMORIA DE LARGO PLAZO:\n{resumen_memoria_lp}")

    return "\n\n".join(partes)
