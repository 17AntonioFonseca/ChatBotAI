"""Fábricas de modelos: o único sítio que fala com o Gemini (nuvem) ou o Ollama (local)."""

from __future__ import annotations

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from .config import Settings


def make_embeddings(settings: Settings) -> Embeddings:
    if settings.is_local:
        from langchain_ollama import OllamaEmbeddings

        return OllamaEmbeddings(model=settings.ollama_embedding_model, base_url=settings.ollama_base_url, keep_alive=settings.ollama_keep_alive)

    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    return GoogleGenerativeAIEmbeddings(model=settings.embedding_model, google_api_key=settings.api_key)


def make_llm(settings: Settings) -> BaseChatModel:
    if settings.is_local:
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=settings.ollama_chat_model,
            base_url=settings.ollama_base_url,
            num_predict=settings.max_output_tokens,
            num_ctx=settings.ollama_num_ctx,
            keep_alive=settings.ollama_keep_alive,
            reasoning=settings.ollama_reasoning,
            temperature=0.3,
        )

    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=settings.chat_model,
        max_output_tokens=settings.max_output_tokens,
        google_api_key=settings.api_key,
    )
