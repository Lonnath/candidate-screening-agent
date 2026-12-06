"""Persistence models: candidates, conversations, answers, decisions and interviews."""

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, TSTZRANGE, ExcludeConstraint, Range
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .extensions import db


class EstadoCandidato(enum.StrEnum):
    EN_CONVERSACION = "en_conversacion"
    AVANZA = "avanza"
    DESCARTADO = "descartado"
    ESCALADO = "escalado"


class Vacante(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(200))
    descripcion: Mapped[str] = mapped_column(Text)
    activa: Mapped[bool] = mapped_column(default=True)
    # The opening's interview schedule (see dominio/agenda.py).
    entrevistador: Mapped[str] = mapped_column(String(200), default="Equipo de reclutamiento")
    zona_horaria: Mapped[str] = mapped_column(String(64), default="UTC")
    duracion_entrevista_min: Mapped[int] = mapped_column(default=45)
    agenda: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # Monthly salary offered (optional: some openings do not publish it). Whole amounts.
    sueldo_min: Mapped[int | None]
    sueldo_max: Mapped[int | None]
    moneda: Mapped[str] = mapped_column(String(3), default="USD", server_default="USD")

    preguntas: Mapped[list["PreguntaFiltro"]] = relationship(
        back_populates="vacante", order_by="PreguntaFiltro.orden"
    )


class PreguntaFiltro(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    vacante_id: Mapped[int] = mapped_column(ForeignKey("vacante.id"))
    texto: Mapped[str] = mapped_column(Text)
    criterio: Mapped[str] = mapped_column(Text)  # what counts as "met" (for the LLM)
    # The same condition in verifiable form (for the local model); see dominio/evaluacion.py.
    regla: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    eliminatoria: Mapped[bool] = mapped_column(default=False)
    orden: Mapped[int] = mapped_column(default=0)

    vacante: Mapped[Vacante] = relationship(back_populates="preguntas")


class Candidato(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    vacante_id: Mapped[int] = mapped_column(ForeignKey("vacante.id"))
    nombre: Mapped[str | None] = mapped_column(String(200))
    contacto: Mapped[str | None] = mapped_column(String(200))
    # Monthly salary the candidate asks for when applying (optional), in the opening's currency.
    sueldo_deseado: Mapped[int | None]
    estado: Mapped[EstadoCandidato] = mapped_column(
        Enum(EstadoCandidato, native_enum=False), default=EstadoCandidato.EN_CONVERSACION
    )
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    vacante: Mapped[Vacante] = relationship()


class Conversacion(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    candidato_id: Mapped[int] = mapped_column(ForeignKey("candidato.id"))
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    candidato: Mapped[Candidato] = relationship()


class Mensaje(db.Model):
    """A conversation turn in neutral format (see agente/mensajes.py)."""

    id: Mapped[int] = mapped_column(primary_key=True)
    conversacion_id: Mapped[int] = mapped_column(ForeignKey("conversacion.id"), index=True)
    rol: Mapped[str] = mapped_column(String(20))  # usuario | modelo | herramienta
    contenido: Mapped[dict[str, Any]] = mapped_column(JSONB)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Respuesta(db.Model):
    __table_args__ = (UniqueConstraint("candidato_id", "pregunta_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    candidato_id: Mapped[int] = mapped_column(ForeignKey("candidato.id"))
    pregunta_id: Mapped[int] = mapped_column(ForeignKey("pregunta_filtro.id"))
    texto: Mapped[str] = mapped_column(Text)
    cumple: Mapped[bool | None]  # None = uncertain → the rule escalates
    justificacion: Mapped[str] = mapped_column(Text)


class Decision(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    candidato_id: Mapped[int] = mapped_column(ForeignKey("candidato.id"))
    resultado: Mapped[str] = mapped_column(String(20))
    motivos: Mapped[list[str]] = mapped_column(JSONB)
    origen: Mapped[str] = mapped_column(String(20))  # "reglas" | "humano"
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Entrevista(db.Model):
    # No double bookings: an interviewer cannot have two overlapping ranges.
    __table_args__ = (
        ExcludeConstraint(
            ("entrevistador", "="), ("horario", "&&"), name="entrevista_sin_solape", using="gist"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    candidato_id: Mapped[int] = mapped_column(ForeignKey("candidato.id"), unique=True)
    entrevistador: Mapped[str] = mapped_column(String(200))
    horario: Mapped[Range[datetime]] = mapped_column(TSTZRANGE)
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
