"""Implementation of each tool. They receive input already validated."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import IntegrityError

from ..dominio import agenda
from ..dominio.decision import Evaluacion, Requisito, Resultado, decidir
from ..extensions import db
from ..models import (
    Candidato,
    Decision,
    Entrevista,
    EstadoCandidato,
    PreguntaFiltro,
    Respuesta,
    Vacante,
)
from . import esquemas

if TYPE_CHECKING:
    from . import Contexto


class ErrorHerramienta(Exception):
    pass


_ESTADO_POR_RESULTADO = {
    Resultado.AVANZA: EstadoCandidato.AVANZA,
    Resultado.DESCARTA: EstadoCandidato.DESCARTADO,
    Resultado.ESCALA: EstadoCandidato.ESCALADO,
}


def _candidato(ctx: Contexto) -> Candidato:
    candidato = db.session.get(Candidato, ctx.candidato_id)
    if candidato is None:
        raise ErrorHerramienta("Candidato no encontrado")
    return candidato


def agenda_de(vacante: Vacante) -> agenda.Agenda:
    return agenda.Agenda.desde_json(
        vacante.agenda or {}, vacante.duracion_entrevista_min, vacante.zona_horaria
    )


def horarios_libres(vacante: Vacante, ahora: datetime, cantidad: int) -> list[datetime]:
    """Free slots of the opening's interviewer (also used by the panel API)."""
    ocupadas = db.session.scalars(
        select(Entrevista.horario).filter_by(entrevistador=vacante.entrevistador)
    )
    return agenda.huecos_libres(
        agenda_de(vacante), [(r.lower, r.upper) for r in ocupadas], ahora, cantidad
    )


def consultar_requisitos(ctx: Contexto, _: esquemas.ConsultarRequisitos) -> dict[str, Any]:
    vacante = _candidato(ctx).vacante
    return {
        "vacante": {"titulo": vacante.titulo, "descripcion": vacante.descripcion},
        "preguntas": [
            {"pregunta_id": p.id, "texto": p.texto, "criterio": p.criterio, "regla": p.regla}
            for p in vacante.preguntas
        ],
    }


def registrar_respuesta(ctx: Contexto, e: esquemas.RegistrarRespuesta) -> dict[str, Any]:
    candidato = _candidato(ctx)
    pregunta = db.session.get(PreguntaFiltro, e.pregunta_id)
    if pregunta is None or pregunta.vacante_id != candidato.vacante_id:
        raise ErrorHerramienta("La pregunta no pertenece a la vacante del candidato")

    respuesta = db.session.scalar(
        select(Respuesta).filter_by(candidato_id=candidato.id, pregunta_id=pregunta.id)
    ) or Respuesta(candidato_id=candidato.id, pregunta_id=pregunta.id)
    respuesta.texto, respuesta.cumple, respuesta.justificacion = e.texto, e.cumple, e.justificacion
    db.session.add(respuesta)
    db.session.commit()

    respondidas = set(
        db.session.scalars(select(Respuesta.pregunta_id).filter_by(candidato_id=candidato.id))
    )
    pendientes = [p.id for p in candidato.vacante.preguntas if p.id not in respondidas]
    return {"ok": True, "preguntas_pendientes": pendientes}


def cambiar_estado(ctx: Contexto, e: esquemas.CambiarEstado) -> dict[str, Any]:
    candidato = _candidato(ctx)
    requisitos = [Requisito(p.id, p.eliminatoria) for p in candidato.vacante.preguntas]
    respuestas = db.session.scalars(select(Respuesta).filter_by(candidato_id=candidato.id))
    decision = decidir(requisitos, [Evaluacion(r.pregunta_id, r.cumple) for r in respuestas])

    candidato.estado = _ESTADO_POR_RESULTADO[decision.resultado]
    db.session.add(
        Decision(
            candidato_id=candidato.id,
            resultado=decision.resultado,
            motivos=decision.motivos,
            origen="reglas",
        )
    )
    db.session.commit()
    return {
        "resultado": decision.resultado,
        "coincide_con_propuesta": decision.resultado == e.propuesta,
    }


def escalar_humano(ctx: Contexto, e: esquemas.EscalarHumano) -> dict[str, Any]:
    candidato = _candidato(ctx)
    candidato.estado = EstadoCandidato.ESCALADO
    db.session.add(
        Decision(candidato_id=candidato.id, resultado="escala", motivos=[e.motivo], origen="agente")
    )
    db.session.commit()
    return {"ok": True}


def consultar_horarios(ctx: Contexto, _: esquemas.ConsultarHorarios) -> dict[str, Any]:
    candidato = _candidato(ctx)
    if candidato.estado != EstadoCandidato.AVANZA:
        raise ErrorHerramienta("Solo se ofrecen horarios a candidatos que avanzan")
    vacante = candidato.vacante
    huecos = horarios_libres(vacante, datetime.now(UTC), ctx.horarios_ofrecidos)
    if not huecos:
        raise ErrorHerramienta("No hay horarios libres en las próximas semanas")
    return {
        "zona_horaria": vacante.zona_horaria,
        "duracion_min": vacante.duracion_entrevista_min,
        "horarios": [
            {"opcion": i, "inicio": h.isoformat(timespec="minutes")}
            for i, h in enumerate(huecos, start=1)
        ],
    }


def agendar_entrevista(ctx: Contexto, e: esquemas.AgendarEntrevista) -> dict[str, Any]:
    candidato = _candidato(ctx)
    if candidato.estado != EstadoCandidato.AVANZA:
        raise ErrorHerramienta("Solo se agenda entrevista a candidatos que avanzan")
    vacante = candidato.vacante
    plan = agenda_de(vacante)
    try:
        fin = agenda.validar_horario(e.inicio, plan.duracion, datetime.now(UTC))
    except agenda.HorarioInvalido as err:
        raise ErrorHerramienta(str(err)) from err
    if not plan.contiene(e.inicio):
        raise ErrorHerramienta("Ese horario no está en la agenda; usa uno de consultar_horarios")

    db.session.add(
        Entrevista(
            candidato_id=candidato.id,
            entrevistador=vacante.entrevistador,
            horario=Range(e.inicio, fin, bounds="[)"),
        )
    )
    try:
        db.session.commit()
    except IntegrityError as err:
        db.session.rollback()
        raise ErrorHerramienta(
            "Ese horario ya no está disponible o el candidato ya tiene entrevista"
        ) from err
    local = e.inicio.astimezone(plan.zona)
    return {
        "ok": True,
        "inicio": local.isoformat(timespec="minutes"),
        "zona_horaria": vacante.zona_horaria,
    }
