"""Íconos SVG y definición declarativa del Bento Grid de inicio."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

ICONOS: dict[str, str] = {
    "inicio": (
        "<svg viewBox='0 0 24 24' aria-hidden='true'>"
        "<rect x='3' y='3' width='7.5' height='7.5' rx='1.5'/>"
        "<rect x='13.5' y='3' width='7.5' height='7.5' rx='1.5'/>"
        "<rect x='3' y='13.5' width='7.5' height='7.5' rx='1.5'/>"
        "<rect x='13.5' y='13.5' width='7.5' height='7.5' rx='1.5'/>"
        "</svg>"
    ),
    "tasador": (
        "<svg viewBox='0 0 24 24' aria-hidden='true'>"
        "<path d='M3 10.5L12 3l9 7.5'/>"
        "<path d='M5 9v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9'/>"
        "<path d='M12 10v7'/>"
        "<path d='M14.5 11.5c0-1-1.1-1.5-2.5-1.5s-2.5.5-2.5 1.75c0 2.25 5 1.25 5 3.5 0 1.25-1.1 1.75-2.5 1.75s-2.5-.5-2.5-1.5'/>"
        "</svg>"
    ),
    "mercado": (
        "<svg viewBox='0 0 24 24' aria-hidden='true'>"
        "<path d='M3 3v18h18'/>"
        "<rect x='7' y='12' width='3' height='5' rx='0.5'/>"
        "<rect x='12.5' y='8' width='3' height='9' rx='0.5'/>"
        "<rect x='18' y='5' width='3' height='12' rx='0.5'/>"
        "</svg>"
    ),
    "chat": (
        "<svg viewBox='0 0 24 24' aria-hidden='true'>"
        "<path d='M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z'/>"
        "<path d='M8 11h8'/>"
        "<path d='M8 14.5h5'/>"
        "</svg>"
    ),
    "pipeline": (
        "<svg viewBox='0 0 24 24' aria-hidden='true'>"
        "<ellipse cx='12' cy='5' rx='8' ry='3'/>"
        "<path d='M4 5v6c0 1.66 3.58 3 8 3s8-1.34 8-3V5'/>"
        "<path d='M4 11v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6'/>"
        "</svg>"
    ),
    "bitacora": (
        "<svg viewBox='0 0 24 24' aria-hidden='true'>"
        "<path d='M4 19.5A2.5 2.5 0 0 1 6.5 17H20'/>"
        "<path d='M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z'/>"
        "<path d='M9 7h6'/>"
        "<path d='M9 11h6'/>"
        "<path d='M9 15h4'/>"
        "</svg>"
    ),
}


@dataclass(frozen=True)
class TarjetaBento:
    id_icono: str
    titulo: str
    subtitulo: str
    href: str
    columnas: int


TARJETAS_BENTO: tuple[TarjetaBento, ...] = (
    TarjetaBento(
        id_icono="chat",
        titulo="Chat",
        subtitulo="Preguntas de una captación o de la gerencia.",
        href="Chat",
        columnas=6,
    ),
    TarjetaBento(
        id_icono="tasador",
        titulo="Tasador",
        subtitulo="Un inmueble, un precio y un rango.",
        href="Tasador",
        columnas=6,
    ),
    TarjetaBento(
        id_icono="mercado",
        titulo="Mercado",
        subtitulo="Qué se está pidiendo, barrio por barrio.",
        href="Mercado",
        columnas=4,
    ),
    TarjetaBento(
        id_icono="pipeline",
        titulo="Pipeline",
        subtitulo="Calidad de los datos",
        href="Pipeline",
        columnas=4,
    ),
    TarjetaBento(
        id_icono="bitacora",
        titulo="Bitácora",
        subtitulo="Qué se probó y qué se dejó fuera",
        href="Bitacora",
        columnas=4,
    ),
)


def render_hero_inicio(logo_path: Path) -> str:
    """Construye el HTML del encabezado centrado de la página de inicio."""
    logo_html = ""
    if logo_path.exists():
        logo_b64 = base64.b64encode(logo_path.read_bytes()).decode()
        logo_html = f"<img class='bento-logo' alt='LoomPy' src='data:image/png;base64,{logo_b64}'/>"

    return "".join(
        [
            "<div class='bento-hero'>",
            logo_html,
            "<div class='bento-hero-title'>Trabajo Práctico Integrador</div>",
            "<p class='bento-hero-sub'>Situación 1 - Sugerir un precio de publicación cuando una inmobiliaria captura un inmueble en CABA</p>",
            "</div>",
        ]
    )


def render_tarjeta_bento(tarjeta: TarjetaBento, orden: int = 0) -> str:
    """Construye el HTML de una tarjeta individual del Bento Grid (para usar con st.page_link)."""
    icono_svg = ICONOS.get(tarjeta.id_icono, "")
    demora = 0.12 + orden * 0.07
    return (
        f"<div class='bento-card bento-item' style='animation-delay:{demora:.2f}s'>"
        f"<span class='bento-icon'>{icono_svg}</span>"
        "<div class='bento-content'>"
        f"<div class='bento-title'>{tarjeta.titulo}</div>"
        f"<p class='bento-sub'>{tarjeta.subtitulo}</p>"
        "</div>"
        "</div>"
    )


def render_bento_inicio(logo_path: Path) -> str:
    """Construye el HTML completo del Bento Grid (fallback sin st.page_link)."""
    partes = [
        "<div class='bento-grid'>",
        render_hero_inicio(logo_path).replace(
            "<div class='bento-hero'>", "<div class='bento-hero bento-span-12'>", 1
        ),
    ]

    for orden, tarjeta in enumerate(TARJETAS_BENTO):
        icono_svg = ICONOS.get(tarjeta.id_icono, "")
        demora = 0.12 + orden * 0.07
        partes.append(
            f"<a class='bento-card bento-item bento-span-{tarjeta.columnas}' href='{tarjeta.href}' target='_self' style='animation-delay:{demora:.2f}s'>"
            f"<span class='bento-icon'>{icono_svg}</span>"
            "<div class='bento-content'>"
            f"<div class='bento-title'>{tarjeta.titulo}</div>"
            f"<p class='bento-sub'>{tarjeta.subtitulo}</p>"
            "</div>"
            "</a>"
        )

    partes.append("</div>")
    return "".join(partes)


def _svg_data_uri(svg: str) -> str:
    """Convierte un SVG inline de ICONOS en data URI base64 listo para CSS mask-image."""
    svg_mask = svg.replace(
        "<svg ",
        "<svg xmlns='http://www.w3.org/2000/svg' fill='none' stroke='#000' "
        "stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round' ",
        1,
    )
    codificado = base64.b64encode(svg_mask.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{codificado}"


def css_iconos_sidebar() -> str:
    """Genera el bloque <style> que agrega los íconos SVG de Inicio al sidebar."""
    rutas = [
        ("li:first-child a[href$='/']", "inicio"),
        ("a[href$='/Tasador' i]", "tasador"),
        ("a[href$='/Mercado' i]", "mercado"),
        ("a[href$='/Pipeline' i]", "pipeline"),
        ("a[href$='/Chat' i]", "chat"),
        ("a[href$='/Bitacora' i]", "bitacora"),
    ]
    reglas = [
        "[data-testid='stSidebarNav'] a {"
        "  display: flex !important;"
        "  align-items: center !important;"
        "  gap: 0.55rem !important;"
        "  padding: 0.5rem 0.65rem !important;"
        "}",
        "[data-testid='stSidebarNav'] a::before {"
        "  content: '';"
        "  display: inline-block;"
        "  width: 17px;"
        "  height: 17px;"
        "  flex-shrink: 0;"
        "  background-color: currentColor;"
        "  -webkit-mask-size: contain;"
        "  mask-size: contain;"
        "  -webkit-mask-repeat: no-repeat;"
        "  mask-repeat: no-repeat;"
        "  -webkit-mask-position: center;"
        "  mask-position: center;"
        "}",
    ]
    for selector, clave in rutas:
        svg = ICONOS.get(clave)
        if not svg:
            continue
        uri = _svg_data_uri(svg)
        reglas.append(
            f"[data-testid='stSidebarNav'] {selector}::before {{"
            f"  -webkit-mask-image: url(\"{uri}\");"
            f"  mask-image: url(\"{uri}\");"
            f"}}"
        )
    return "<style>\n" + "\n".join(reglas) + "\n</style>"
