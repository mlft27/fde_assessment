"""LangChain model clients, pointed at the configured (US) endpoint."""

import os

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from .config import Settings

# LangSmith tracing would send customer RFQs to another service, so it stays off.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"


def chat_model(settings: Settings) -> ChatOpenAI:
    if not (settings.api_key and settings.model_name):
        raise SystemExit("Set OPENAI_API_KEY and MODEL_NAME in .env")
    return ChatOpenAI(
        model=settings.model_name, api_key=settings.api_key, base_url=settings.base_url,
        temperature=0,  # the same RFQ should give the same draft
        store=False,  # do not keep customer RFQs at the provider
    )


def embedding_model(settings: Settings) -> OpenAIEmbeddings:
    if not settings.embedding_model:
        raise SystemExit("Set OPENAI_EMBEDDING_MODEL in .env")
    return OpenAIEmbeddings(model=settings.embedding_model, api_key=settings.api_key,
                            base_url=settings.base_url)
