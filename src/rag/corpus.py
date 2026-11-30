"""Del markdown y los PDF a la tabla de fragmentos que publica el Gold."""

from __future__ import annotations

import hashlib
import re
import threading
from pathlib import Path

import duckdb
import pandas as pd

from src.config import DOCS_INTERNO, DOCS_REFERENCIA, PUBLISHED, SILVER, STAGING
from src.rag.chunking import bloques
from src.rag.texto import sin_acentos


_VERSION_LOCK = threading.Lock()
_VERSION_CACHE: tuple[tuple, str] | None = None


def version_manual_actual() -> str:
    """Hash corto del corpus. Cambia si cambia el manual o la normativa."""
    global _VERSION_CACHE
    archivos = list(archivos_corpus())
    firma = tuple((path.name, path.stat().st_mtime_ns, path.stat().st_size) for path in archivos)
    with _VERSION_LOCK:
        if _VERSION_CACHE is not None and _VERSION_CACHE[0] == firma:
            return _VERSION_CACHE[1]
        resumen = hashlib.sha256()
        for path in archivos:
            resumen.update(path.name.encode("utf-8"))
            resumen.update(b"\0")
            resumen.update(path.read_bytes())
            resumen.update(b"\0")
        version = resumen.hexdigest()[:12]
        _VERSION_CACHE = (firma, version)
        return version


def fragmentar() -> tuple[pd.DataFrame, pd.DataFrame]:
    version = version_manual_actual()
    documentos = []
    fragmentos = []
    for path in archivos_corpus():
        slug = _slug_documento(path)
        tema_fijo = _tema_referencia(path)
        piezas = _piezas_documento(path)
        texto_doc = "\n\n".join(texto for _, texto in piezas)
        documentos.append({
            "fuente": path.name,
            "texto": texto_doc,
            "caracteres": len(texto_doc),
            "version_manual": version,
        })
        numero = 0
        for pagina, texto in piezas:
            for bloque in bloques(texto, tema_fijo=tema_fijo):
                numero += 1
                fragmentos.append({
                    "id_fragmento": f"{slug}-{numero:03d}",
                    "fuente": path.name,
                    "documento": path.name,
                    "titulo": bloque["titulo"] or _titulo_documento(path),
                    "seccion": bloque["seccion"],
                    "tema": bloque["tema"],
                    "version_manual": version,
                    "vigente": True,
                    "orden": len(fragmentos) + 1,
                    "n_fragmento": bloque["n_fragmento"],
                    "pagina": int(pagina),
                    "texto": bloque["texto"],
                    "n_caracteres": len(bloque["texto"]),
                })
    columnas = [
        "id_fragmento", "fuente", "documento", "titulo", "seccion", "tema",
        "version_manual", "vigente", "orden", "n_fragmento", "pagina", "texto", "n_caracteres",
    ]
    if not fragmentos:
        return pd.DataFrame(documentos), pd.DataFrame(columns=columnas)
    return pd.DataFrame(documentos), pd.DataFrame(fragmentos)[columnas]


def refrescar_fragmentos_publicados() -> pd.DataFrame:
    """Republica solo los fragmentos, sin rehacer el resto del Gold."""
    documentos, fragmentos = fragmentar()
    if fragmentos.empty:
        raise RuntimeError("El corpus del RAG no produjo fragmentos")
    if PUBLISHED.exists():
        fragmentos.to_parquet(PUBLISHED / "gold_fragmentos.parquet", index=False)
        _reemplazar_tabla(PUBLISHED / "gold.duckdb", PUBLISHED / "gold_fragmentos.parquet")
    if STAGING.exists():
        fragmentos.to_parquet(STAGING / "gold_fragmentos.parquet", index=False)
        _reemplazar_tabla(STAGING / "gold.duckdb", STAGING / "gold_fragmentos.parquet")
    if SILVER.exists():
        documentos.to_parquet(SILVER / "documentos.parquet", index=False)
    return fragmentos


def archivos_corpus() -> list[Path]:
    """Manual de tasación más la normativa. El README de referencia no se indexa."""
    archivos = [
        path for path in DOCS_INTERNO.glob("manual*.md")
        if path.is_file() and path.stat().st_size > 0
    ]
    if DOCS_REFERENCIA.exists():
        for path in DOCS_REFERENCIA.iterdir():
            if not path.is_file() or path.stat().st_size == 0:
                continue
            if path.suffix.lower() not in {".md", ".pdf"}:
                continue
            if path.name.lower() == "readme.md":
                continue
            archivos.append(path)
    return sorted(archivos, key=lambda path: path.name.lower())


def _piezas_documento(path: Path) -> list[tuple[int, str]]:
    if path.suffix.lower() == ".pdf":
        titulo = _titulo_documento(path)
        return [
            (pagina, f"# {titulo} — página {pagina}\n\n{texto}")
            for pagina, texto in _paginas_pdf(path)
        ]
    texto = path.read_text(encoding="utf-8")
    if path.parent.name == "referencia" and not texto.lstrip().startswith("#"):
        texto = f"# {_titulo_documento(path)}\n\n{texto}"
    return [(0, texto)]


def _paginas_pdf(path: Path) -> list[tuple[int, str]]:
    from pypdf import PdfReader

    lector = PdfReader(str(path))
    paginas = []
    for numero, pagina in enumerate(lector.pages, start=1):
        try:
            extraido = pagina.extract_text() or ""
        except Exception:
            continue
        limpio = _limpiar_pdf(extraido)
        if len(limpio) >= 40:
            paginas.append((numero, limpio))
    return paginas


def _limpiar_pdf(texto: str) -> str:
    texto = texto.replace("\x00", " ").replace("\u00ad", "")
    lineas = [" ".join(linea.split()) for linea in texto.splitlines()]
    return "\n".join(linea for linea in lineas if linea).strip()


def _slug_documento(path: Path) -> str:
    if path.stem.startswith("manual"):
        return path.stem
    nombre = sin_acentos(path.stem).lower()
    if "26994" in nombre or nombre.startswith("ar190"):
        return "codigo_civil"
    if "edificacion" in nombre:
        return "codigo_edificacion"
    if "urbanistico" in nombre or "cuerpo principal" in nombre:
        return "codigo_urbanistico"
    if "1558" in nombre or nombre.startswith("decreto"):
        return "decreto_1558"
    if "25326" in nombre:
        return "ley_25326"
    slug = re.sub(r"[^a-z0-9]+", "_", nombre).strip("_")
    return slug[:48] or "documento"


def _titulo_documento(path: Path) -> str:
    return {
        "codigo_civil": "Código Civil y Comercial",
        "codigo_edificacion": "Código de Edificación",
        "codigo_urbanistico": "Código Urbanístico",
        "decreto_1558": "Decreto 1558/2001",
        "ley_25326": "Ley 25.326",
    }.get(_slug_documento(path), path.stem)


def _tema_referencia(path: Path) -> str | None:
    return {
        "codigo_civil": "codigo_civil",
        "codigo_edificacion": "edificacion",
        "codigo_urbanistico": "urbanismo",
        "decreto_1558": "proteccion_datos",
        "ley_25326": "proteccion_datos",
    }.get(_slug_documento(path))


def _reemplazar_tabla(base: Path, parquet: Path) -> None:
    if not base.exists():
        return
    try:
        con = duckdb.connect(str(base))
        con.execute("DROP TABLE IF EXISTS gold_fragmentos")
        con.execute(
            f"CREATE TABLE gold_fragmentos AS SELECT * FROM read_parquet('{parquet.as_posix()}')"
        )
        con.close()
    except Exception as exc:
        print(f"  gold_fragmentos no se actualizó en {base.name}: {exc}")
