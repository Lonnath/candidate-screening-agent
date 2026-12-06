"""Recruiter panel API: candidates, evaluations, decisions and interviews.

The openings CRUD lives in api/vacantes.py.

Everything internal is visible here (evaluated answers, reasons, tool calls): it is the
recruitment team's view. No authentication.
"""

from datetime import UTC, datetime
from typing import Any, Literal

from flask import Blueprint, abort, jsonify, request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from ..agente import historial
from ..agente.mensajes import Rol
from ..extensions import db
from ..models import (
    Candidato,
    Conversacion,
    Decision,
    Entrevista,
    EstadoCandidato,
    Mensaje,
    Respuesta,
)
from .routes import validar

bp = Blueprint("panel", __name__, url_prefix="/panel")


class DecisionHumana(BaseModel):
    resultado: Literal["avanza", "descarta"]
    motivo: str = Field(min_length=1, max_length=1000)


_ESTADO = {"avanza": EstadoCandidato.AVANZA, "descarta": EstadoCandidato.DESCARTADO}


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _entrevista(e: Entrevista | None) -> dict[str, Any] | None:
    if e is None:
        return None
    return {
        "inicio": _iso(e.horario.lower),
        "fin": _iso(e.horario.upper),
        "entrevistador": e.entrevistador,
    }


def _sueldo(c: Candidato) -> dict[str, Any] | None:
    """Candidate's desired salary compared with the range their opening offers."""
    if c.sueldo_deseado is None:
        return None
    v = c.vacante
    if v.sueldo_min is None and v.sueldo_max is None:
        comparacion = None  # the opening does not publish a salary: nothing to compare against
    elif v.sueldo_max is not None and c.sueldo_deseado > v.sueldo_max:
        comparacion = "por_encima"
    elif v.sueldo_min is not None and c.sueldo_deseado < v.sueldo_min:
        comparacion = "por_debajo"
    else:
        comparacion = "dentro"
    return {
        "deseado": c.sueldo_deseado,
        "moneda": v.moneda,
        "min": v.sueldo_min,
        "max": v.sueldo_max,
        "comparacion": comparacion,
    }


def _candidato(id_: int) -> Candidato:
    c = db.session.get(Candidato, id_)
    if c is None:
        abort(404, "Candidato no encontrado")
    return c


@bp.get("/resumen")
def resumen():
    conteo = dict(
        db.session.execute(select(Candidato.estado, func.count()).group_by(Candidato.estado)).all()
    )
    proximas = db.session.scalar(
        select(func.count())
        .select_from(Entrevista)
        .where(func.lower(Entrevista.horario) > datetime.now(UTC))
    )
    return {
        "total": sum(conteo.values()),
        "por_estado": {e.value: conteo.get(e, 0) for e in EstadoCandidato},
        "entrevistas_proximas": proximas or 0,
    }


@bp.get("/candidatos")
def candidatos():
    consulta = select(Candidato).order_by(Candidato.creado_en.desc())
    if estado := request.args.get("estado"):
        if estado not in {e.value for e in EstadoCandidato}:
            abort(422, "Estado desconocido")
        consulta = consulta.filter_by(estado=EstadoCandidato(estado))
    filas = db.session.scalars(consulta).all()
    ids = [c.id for c in filas]
    entrevistas = {
        e.candidato_id: e
        for e in db.session.scalars(select(Entrevista).where(Entrevista.candidato_id.in_(ids)))
    }
    ultimas: dict[int, Decision] = {}
    for d in db.session.scalars(
        select(Decision).where(Decision.candidato_id.in_(ids)).order_by(Decision.id)
    ):
        ultimas[d.candidato_id] = d
    respondidas = dict(
        db.session.execute(
            select(Respuesta.candidato_id, func.count())
            .where(Respuesta.candidato_id.in_(ids))
            .group_by(Respuesta.candidato_id)
        ).all()
    )
    return jsonify(
        [
            {
                "id": c.id,
                "nombre": c.nombre,
                "contacto": c.contacto,
                "vacante": c.vacante.titulo,
                "estado": c.estado.value,
                "creado_en": _iso(c.creado_en),
                "respondidas": respondidas.get(c.id, 0),
                "preguntas": len(c.vacante.preguntas),
                "ultima_decision": (
                    {"resultado": ultimas[c.id].resultado, "origen": ultimas[c.id].origen}
                    if c.id in ultimas
                    else None
                ),
                "entrevista": _entrevista(entrevistas.get(c.id)),
                "sueldo": _sueldo(c),
            }
            for c in filas
        ]
    )


def _transcripcion(conversacion_ids: list[int]) -> list[dict[str, Any]]:
    eventos: list[dict[str, Any]] = []
    for cid in conversacion_ids:
        anterior = None
        for t in historial.cargar(cid):
            if t.rol is Rol.USUARIO:
                eventos.append({"tipo": "mensaje", "rol": "candidato", "texto": t.texto})
            elif t.rol is Rol.MODELO and t.texto:
                eventos.append({"tipo": "mensaje", "rol": "agente", "texto": t.texto})
            elif t.rol is Rol.HERRAMIENTA and anterior is not None:
                for llamada, r in zip(anterior.llamadas, t.resultados, strict=False):
                    eventos.append(
                        {
                            "tipo": "herramienta",
                            "nombre": llamada.nombre,
                            "argumentos": llamada.argumentos,
                            "resultado": r.datos,
                        }
                    )
            anterior = t
    return eventos


@bp.get("/candidatos/<int:id_>")
def candidato(id_: int):
    c = _candidato(id_)
    respuestas = {
        r.pregunta_id: r for r in db.session.scalars(select(Respuesta).filter_by(candidato_id=c.id))
    }
    decisiones = db.session.scalars(
        select(Decision).filter_by(candidato_id=c.id).order_by(Decision.id)
    )
    conversaciones = db.session.scalars(
        select(Conversacion.id).filter_by(candidato_id=c.id).order_by(Conversacion.id)
    ).all()
    return {
        "id": c.id,
        "nombre": c.nombre,
        "contacto": c.contacto,
        "estado": c.estado.value,
        "creado_en": _iso(c.creado_en),
        "vacante": {"id": c.vacante.id, "titulo": c.vacante.titulo},
        "sueldo": _sueldo(c),
        "respuestas": [
            {
                "pregunta_id": p.id,
                "pregunta": p.texto,
                "criterio": p.criterio,
                "eliminatoria": p.eliminatoria,
                "respuesta": respuestas[p.id].texto if p.id in respuestas else None,
                "cumple": respuestas[p.id].cumple if p.id in respuestas else None,
                "respondida": p.id in respuestas,
                "justificacion": respuestas[p.id].justificacion if p.id in respuestas else None,
            }
            for p in c.vacante.preguntas
        ],
        "decisiones": [
            {
                "resultado": d.resultado,
                "motivos": d.motivos,
                "origen": d.origen,
                "creada_en": _iso(d.creada_en),
            }
            for d in decisiones
        ],
        "entrevista": _entrevista(
            db.session.scalar(select(Entrevista).filter_by(candidato_id=c.id))
        ),
        "conversacion": _transcripcion(list(conversaciones)),
    }


@bp.post("/candidatos/<int:id_>/decision")
def decidir_a_mano(id_: int):
    """A person resolves it (for example, an escalated case). Recorded with a human origin."""
    datos = validar(DecisionHumana)
    c = _candidato(id_)
    c.estado = _ESTADO[datos.resultado]
    db.session.add(
        Decision(
            candidato_id=c.id, resultado=datos.resultado, motivos=[datos.motivo], origen="humano"
        )
    )
    db.session.commit()
    return {"id": c.id, "estado": c.estado.value}


@bp.delete("/candidatos/<int:id_>")
def eliminar(id_: int):
    c = _candidato(id_)
    conversaciones = select(Conversacion.id).filter_by(candidato_id=c.id)
    db.session.execute(delete(Mensaje).where(Mensaje.conversacion_id.in_(conversaciones)))
    for modelo in (Conversacion, Respuesta, Decision, Entrevista):
        db.session.execute(delete(modelo).filter_by(candidato_id=c.id))
    db.session.delete(c)
    db.session.commit()
    return "", 204


@bp.get("/entrevistas")
def entrevistas():
    filas = db.session.execute(
        select(Entrevista, Candidato)
        .join(Candidato, Candidato.id == Entrevista.candidato_id)
        .order_by(func.lower(Entrevista.horario))
    ).all()
    return jsonify(
        [
            {
                "candidato_id": c.id,
                "nombre": c.nombre,
                "contacto": c.contacto,
                "vacante": c.vacante.titulo,
                "zona_horaria": c.vacante.zona_horaria,
                **(_entrevista(e) or {}),
            }
            for e, c in filas
        ]
    )
