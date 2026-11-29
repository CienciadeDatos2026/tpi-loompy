"""RAG del manual de tasación y de la normativa de referencia.

El pipeline de precios no vive acá. Este paquete solo fragmenta, indexa y responde.
"""

from src.rag.buscar import recuperar
from src.rag.evaluacion import evaluar
from src.rag.indice import indexar
from src.rag.responder import consultar

__all__ = ["consultar", "evaluar", "indexar", "recuperar"]
