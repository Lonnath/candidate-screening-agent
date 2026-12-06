from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration read from environment variables (or from .env locally)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str

    # Model that drives the conversation:
    #   local  → rules, no AI or internet (default)
    #   ollama → local LLM (requires `ollama serve` and the downloaded model)
    #   gemini → Google API (requires GEMINI_API_KEY)
    modelo_lenguaje: Literal["local", "ollama", "gemini"] = "local"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5-coder:7b"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"

    max_pasos_herramientas: int = 6
    horarios_ofrecidos: int = 5  # how many interview slots are offered to the candidate
