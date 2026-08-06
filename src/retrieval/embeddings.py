from __future__ import annotations

from langchain_core.embeddings import Embeddings
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_openai import OpenAIEmbeddings

from core.config import Settings, normalized_provider


class GeminiEmbeddings(Embeddings):
    def __init__(self, model_name: str, google_api_key: str | None):
        if not google_api_key:
            raise RuntimeError("GOOGLE_API_KEY is required to use Gemini embeddings.")
        self.model = GoogleGenerativeAIEmbeddings(model=model_name, google_api_key=google_api_key)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.model.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self.model.embed_query(text)


class OpenAIEmbeddingModel(Embeddings):
    def __init__(self, model_name: str, openai_api_key: str | None):
        if not openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required to use OpenAI embeddings.")
        self.model = OpenAIEmbeddings(model=model_name, api_key=openai_api_key)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.model.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self.model.embed_query(text)


def build_embeddings(settings: Settings) -> Embeddings:
    provider = normalized_provider(settings)
    if provider == "openai":
        return OpenAIEmbeddingModel(settings.embedding_model, settings.openai_api_key)
    if provider == "gemini":
        return GeminiEmbeddings(settings.embedding_model, settings.google_api_key)
    raise RuntimeError(
        "Unsupported embedding provider for this lab. Set LLM_PROVIDER to 'openai' or 'gemini'."
    )
