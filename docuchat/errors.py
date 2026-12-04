"""Erros de domínio e tradução de exceções técnicas em mensagens humanas."""

from __future__ import annotations


class DocuChatError(Exception):
    """Erro com mensagem pensada para ser mostrada ao utilizador."""


class EmptyDocumentError(DocuChatError):
    """O PDF não tem texto extraível (ex.: digitalizado, só imagens)."""


class DocumentTooLargeError(DocuChatError):
    pass


class UnsupportedFormatError(DocuChatError):
    pass


def explain_error(exc: BaseException) -> str:
    """Converte erros da API/rede numa frase útil, sem despejar tracebacks no ecrã."""
    if isinstance(exc, DocuChatError):
        return str(exc)

    text = f"{type(exc).__name__}: {exc}".lower()

    if "11434" in text or "ollama" in text:
        return "Não consegui falar com o Ollama. Confirma que está a correr (`ollama serve`) e que os modelos estão descarregados (`ollama pull`)."

    if any(k in text for k in ("429", "resource_exhausted", "quota", "rate limit", "rate_limit")):
        return "Atingiste o limite de pedidos da API (quota). Espera um minuto e tenta outra vez."
    if any(k in text for k in ("api key", "api_key", "401", "403", "permission_denied", "unauthenticated")):
        return "A chave da API foi recusada. Confirma se está correta e se tem acesso ao modelo."
    if any(k in text for k in ("timeout", "timed out", "connection", "unavailable", "503", "network")):
        return "Não consegui contactar o serviço. Verifica a ligação e tenta novamente."
    if "404" in text and "model" in text:
        return "O modelo configurado não existe ou não está disponível para esta chave."
    return "Algo correu mal ao gerar a resposta. Tenta novamente; se persistir, vê os detalhes técnicos abaixo."
