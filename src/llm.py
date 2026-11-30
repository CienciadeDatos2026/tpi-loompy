"""Llamadas a Groq a través de LangChain. La clave queda en el entorno, nunca en el código."""

from __future__ import annotations

from src.config import groq_api_key, groq_model

_MODELOS = None


def modelos() -> list[str]:
    global _MODELOS
    if _MODELOS is None:
        preferido = groq_model()
        _MODELOS = [preferido]
        for extra in ("openai/gpt-oss-120b", "openai/gpt-oss-20b"):
            if extra not in _MODELOS:
                _MODELOS.append(extra)
    return list(_MODELOS)


def completar(sistema: str, usuario: str) -> str:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_groq import ChatGroq

    clave = groq_api_key()
    if not clave:
        raise RuntimeError("Falta GROQ_API_KEY en .env")
    ultimo = None
    for nombre in modelos():
        try:
            llm = ChatGroq(model=nombre, api_key=clave, temperature=0, max_tokens=1024, max_retries=1)
            respuesta = llm.invoke([SystemMessage(content=sistema), HumanMessage(content=usuario)])
            return str(respuesta.content)
        except Exception as exc:
            ultimo = exc
            texto = str(exc).lower()
            if any(k in texto for k in ("model", "decommission", "not found", "404", "429", "rate_limit", "tokens")):
                continue
            raise
    raise RuntimeError(f"Groq no respondió: {ultimo}")


def llm_con_herramientas(herramientas):
    from langchain_groq import ChatGroq

    clave = groq_api_key()
    if not clave:
        raise RuntimeError("Falta GROQ_API_KEY en .env")
    ultimo = None
    for nombre in modelos():
        try:
            llm = ChatGroq(model=nombre, api_key=clave, temperature=0, max_tokens=1024, max_retries=1)
            return llm.bind_tools(herramientas), nombre
        except Exception as exc:
            ultimo = exc
    raise RuntimeError(f"No se pudo preparar el modelo con herramientas: {ultimo}")


def invocar_con_herramientas(mensajes, herramientas, modelo_preferido: str | None = None):
    """Invoca el LLM con herramientas; si un modelo devuelve 429 (TPM limit), rota en caliente al siguiente modelo."""
    from langchain_groq import ChatGroq

    clave = groq_api_key()
    if not clave:
        raise RuntimeError("Falta GROQ_API_KEY en .env")

    candidatos = modelos()
    if modelo_preferido and modelo_preferido in candidatos:
        candidatos = [modelo_preferido] + [m for m in candidatos if m != modelo_preferido]

    ultimo = None
    for nombre in candidatos:
        try:
            llm = ChatGroq(model=nombre, api_key=clave, temperature=0, max_tokens=1024, max_retries=1)
            ai = llm.bind_tools(herramientas).invoke(mensajes)
            return ai, nombre
        except Exception as exc:
            ultimo = exc
            texto = str(exc).lower()
            if any(k in texto for k in ("429", "rate_limit", "tokens", "model", "decommission", "not found", "404", "503")):
                continue
            raise
    raise RuntimeError(f"Groq agotó cuota en los modelos configurados: {ultimo}")
