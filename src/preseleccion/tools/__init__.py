"""Registry of tools exposed to the model (tool calling) with validated inputs."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from ..agente.puerto import EspecHerramienta
from . import esquemas, handlers


@dataclass(frozen=True)
class Contexto:
    candidato_id: int
    horarios_ofrecidos: int = 5


@dataclass(frozen=True)
class Herramienta:
    nombre: str
    descripcion: str
    esquema: type[BaseModel]
    ejecutar: Callable[[Contexto, Any], dict[str, Any]]


HERRAMIENTAS: dict[str, Herramienta] = {
    h.nombre: h
    for h in [
        Herramienta(
            "consultar_requisitos",
            "Devuelve la vacante y sus preguntas de filtro.",
            esquemas.ConsultarRequisitos,
            handlers.consultar_requisitos,
        ),
        Herramienta(
            "registrar_respuesta",
            "Guarda la respuesta del candidato a una pregunta de filtro y si cumple el criterio.",
            esquemas.RegistrarRespuesta,
            handlers.registrar_respuesta,
        ),
        Herramienta(
            "cambiar_estado",
            "Aplica las reglas de decisión y actualiza el estado del candidato.",
            esquemas.CambiarEstado,
            handlers.cambiar_estado,
        ),
        Herramienta(
            "escalar_humano",
            "Deriva la conversación a una persona del equipo de reclutamiento.",
            esquemas.EscalarHumano,
            handlers.escalar_humano,
        ),
        Herramienta(
            "consultar_horarios",
            "Horarios libres para la entrevista de un candidato que avanzó.",
            esquemas.ConsultarHorarios,
            handlers.consultar_horarios,
        ),
        Herramienta(
            "agendar_entrevista",
            "Agenda la entrevista en uno de los horarios de consultar_horarios.",
            esquemas.AgendarEntrevista,
            handlers.agendar_entrevista,
        ),
    ]
}


def especificaciones() -> list[EspecHerramienta]:
    """The tools as described to any model (name, description, schema)."""
    return [
        EspecHerramienta(h.nombre, h.descripcion, h.esquema.model_json_schema())
        for h in HERRAMIENTAS.values()
    ]


def ejecutar(nombre: str, argumentos: dict[str, Any], ctx: Contexto) -> dict[str, Any]:
    """Validates the arguments with Pydantic and runs the tool.

    Never raises exceptions into the agent loop: errors are returned to the model
    as `{"error": ...}` so it can correct itself or escalate.
    """
    herramienta = HERRAMIENTAS.get(nombre)
    if herramienta is None:
        return {"error": f"Herramienta desconocida: {nombre}"}
    try:
        entrada = herramienta.esquema.model_validate(argumentos)
    except ValidationError as e:
        # e.json(): errors may carry non-serializable objects (they are stored in JSONB).
        return {"error": "Argumentos inválidos", "detalle": json.loads(e.json(include_url=False))}
    try:
        return herramienta.ejecutar(ctx, entrada)
    except handlers.ErrorHerramienta as e:
        return {"error": str(e)}
