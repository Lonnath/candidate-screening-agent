"""Language model port: the only thing the agent loop knows about a model.

Every adapter (local rules, Ollama, Gemini) implements `siguiente`: it receives the
instructions, the history in neutral format and the available tools, and returns the
model's next turn (text **or** tool calls).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from .mensajes import Turno


@dataclass(frozen=True)
class EspecHerramienta:
    """Definition of a tool as it is described to the model."""

    nombre: str
    descripcion: str
    parametros: dict[str, Any]  # input JSON Schema (generated with Pydantic)


class ModeloNoDisponible(RuntimeError):
    """The model did not answer or answered something unusable (offline, no key, etc.)."""


class ModeloAgente(Protocol):
    nombre: str

    def siguiente(
        self, sistema: str, historial: Sequence[Turno], herramientas: Sequence[EspecHerramienta]
    ) -> Turno: ...
