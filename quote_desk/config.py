"""Settings read from the environment (.env is loaded if present)."""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

DEFAULT_REVIEW_THRESHOLD = 0.8


@dataclass(frozen=True)
class Settings:
    api_key: str | None = field(repr=False)  # never shown in logs or tracebacks
    model_name: str | None
    embedding_model: str | None
    base_url: str | None
    review_threshold: float


def load_settings(env_file: str | None = ".env") -> Settings:
    """Build Settings. Blank values count as unset. Pass env_file=None to skip .env."""
    if env_file:
        load_dotenv(env_file)

    def get(name: str) -> str | None:
        return os.environ.get(name, "").strip() or None

    threshold = float(get("MATCH_REVIEW_THRESHOLD") or DEFAULT_REVIEW_THRESHOLD)
    if not 0 <= threshold <= 1:
        raise ValueError("MATCH_REVIEW_THRESHOLD must be between 0 and 1")

    return Settings(
        api_key=get("OPENAI_API_KEY"),
        model_name=get("MODEL_NAME"),
        embedding_model=get("OPENAI_EMBEDDING_MODEL"),
        base_url=get("OPENAI_BASE_URL"),
        review_threshold=threshold,
    )
