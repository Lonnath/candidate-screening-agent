"""`ModeloAgente` port adapters and the factory that picks one according to configuration."""

from ...config import Settings
from ..puerto import ModeloAgente


def crear_modelo(settings: Settings) -> ModeloAgente:
    """The only place that knows the concrete implementations (imported on demand)."""
    if settings.modelo_lenguaje == "ollama":
        from .ollama import ModeloOllama

        return ModeloOllama(settings.ollama_url, settings.ollama_model)
    if settings.modelo_lenguaje == "gemini":
        from .gemini import ModeloGemini

        return ModeloGemini(settings.gemini_api_key, settings.gemini_model)
    from .local import ModeloLocal

    return ModeloLocal()
