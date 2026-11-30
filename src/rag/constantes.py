"""Umbrales y nombres del índice. Un solo lugar para el resto del paquete."""

from src.config import ROOT

COLECCION = "manual_tasacion"
MODELO_EMBEDDING = "paraphrase-multilingual-MiniLM-L12-v2"
TOP_RECUPERAR = 8
TOP_CONTEXTO = 4
RRF_K = 60
UMBRAL_DENSO = 0.28
UMBRAL_LEXICO = 1.0
GATE_HIT = 0.95
GATE_RECALL = 0.85
GATE_COBERTURA = 0.95
LIMITE_FRAGMENTO = 900
SOLAPE_FRAGMENTO = 120
EVAL_PATH = ROOT / "eval" / "rag_casos.json"
TEMAS_NORMA = frozenset({"proteccion_datos", "codigo_civil", "edificacion", "urbanismo"})
