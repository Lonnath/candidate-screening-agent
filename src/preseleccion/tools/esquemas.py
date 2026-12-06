"""Inputs of each tool. Pydantic validates them and generates the JSON Schema the model sees."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ConsultarRequisitos(BaseModel):
    pass


class RegistrarRespuesta(BaseModel):
    pregunta_id: int
    texto: str = Field(min_length=1, description="Respuesta del candidato, tal como la dio")
    cumple: bool | None = Field(description="true/false si es claro; null si es dudoso")
    justificacion: str = Field(min_length=1, description="Por qué cumple, no cumple o es dudoso")


class CambiarEstado(BaseModel):
    propuesta: Literal["avanza", "descarta", "escala"] = Field(
        description="Lo que crees que corresponde; el sistema aplica sus reglas y responde"
    )


class EscalarHumano(BaseModel):
    motivo: str = Field(min_length=1)


class ConsultarHorarios(BaseModel):
    pass


class AgendarEntrevista(BaseModel):
    inicio: datetime = Field(
        description="Uno de los `inicio` devueltos por consultar_horarios, copiado tal cual"
    )
