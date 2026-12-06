"""Candidate API: openings, application and chat with the agent.

Privacy: the candidate only receives conversation **text**. Evaluations
(met / not met), criteria, rules and tool calls are internal and only
visible in the recruiter panel (`api/panel.py`).
"""

import json
from typing import Any

from flask import Blueprint, abort, current_app, jsonify, make_response, request
from pydantic import BaseModel, Field, ValidationError

from ..agente import historial
from ..agente.bucle import responder
from ..agente.formato import fecha_legible
from ..agente.mensajes import Rol, Turno
from ..agente.puerto import ModeloNoDisponible
from ..extensions import db
from ..models import Candidato, Conversacion, Entrevista, EstadoCandidato, Vacante

bp = Blueprint("api", __name__)


class NuevoCandidato(BaseModel):
    vacante_id: int
    nombre: str | None = Field(default=None, max_length=200)
    contacto: str | None = Field(default=None, max_length=200)
    sueldo_deseado: int | None = Field(default=None, ge=0, le=10_000_000)  # monthly


class NuevoMensaje(BaseModel):
    texto: str = Field(min_length=1, max_length=4000)


def validar[T: BaseModel](modelo: type[T]) -> T:
    try:
        return modelo.model_validate(request.get_json(silent=True) or {})
    except ValidationError as e:
        detalle = json.loads(e.json(include_url=False))
        abort(make_response(jsonify(error="Entrada inválida", detalle=detalle), 422))


def _cerrada(candidato: Candidato) -> bool:
    if candidato.estado in (EstadoCandidato.DESCARTADO, EstadoCandidato.ESCALADO):
        return True
    return db.session.query(Entrevista.id).filter_by(candidato_id=candidato.id).first() is not None


def _opciones(candidato: Candidato, turnos: list[Turno]) -> list[dict[str, str]]:
    """Time-slot buttons: from the latest `consultar_horarios`, if booking is still pending."""
    if candidato.estado != EstadoCandidato.AVANZA or _cerrada(candidato):
        return []
    for turno in reversed(turnos):
        for r in turno.resultados:
            if r.nombre == "consultar_horarios" and "horarios" in r.datos:
                zona = r.datos["zona_horaria"]
                return [
                    {
                        "texto": fecha_legible(h["inicio"], zona),
                        "valor": f"Opción {h['opcion']}",
                    }
                    for h in r.datos["horarios"]
                ]
    return []


def _visibles(turnos: list[Turno]) -> list[dict[str, Any]]:
    return [
        {"rol": "candidato" if t.rol is Rol.USUARIO else "agente", "texto": t.texto}
        for t in turnos
        if t.rol in (Rol.USUARIO, Rol.MODELO) and t.texto
    ]


@bp.get("/health")
def health():
    return {"status": "ok"}


@bp.get("/salud")
def salud():
    return {"status": "ok", "modelo": current_app.config["MODELO"].nombre}


@bp.get("/vacantes")
def vacantes():
    filas = db.session.query(Vacante).filter_by(activa=True).order_by(Vacante.id)
    return jsonify(
        [
            {
                "id": v.id,
                "titulo": v.titulo,
                "descripcion": v.descripcion,
                "preguntas": len(v.preguntas),
                "duracion_entrevista_min": v.duracion_entrevista_min,
                "sueldo_min": v.sueldo_min,
                "sueldo_max": v.sueldo_max,
                "moneda": v.moneda,
            }
            for v in filas
        ]
    )


@bp.post("/candidatos")
def crear_candidato():
    datos = validar(NuevoCandidato)
    vacante = db.session.get(Vacante, datos.vacante_id)
    if vacante is None or not vacante.activa:
        abort(404, "Vacante no encontrada")
    candidato = Candidato(**datos.model_dump())
    conversacion = Conversacion(candidato=candidato)
    db.session.add_all([candidato, conversacion])
    db.session.commit()
    return {"candidato_id": candidato.id, "conversacion_id": conversacion.id}, 201


def _conversacion(conversacion_id: int) -> Conversacion:
    conversacion = db.session.get(Conversacion, conversacion_id)
    if conversacion is None:
        abort(404, "Conversación no encontrada")
    return conversacion


@bp.get("/conversaciones/<int:conversacion_id>")
def ver_conversacion(conversacion_id: int):
    conversacion = _conversacion(conversacion_id)
    candidato = conversacion.candidato
    turnos = historial.cargar(conversacion_id)
    return {
        "conversacion_id": conversacion.id,
        "vacante": candidato.vacante.titulo,
        "nombre": candidato.nombre,
        "mensajes": _visibles(turnos),
        "opciones": _opciones(candidato, turnos),
        "cerrada": _cerrada(candidato),
    }


@bp.post("/conversaciones/<int:conversacion_id>/mensajes")
def enviar_mensaje(conversacion_id: int):
    datos = validar(NuevoMensaje)
    conversacion = _conversacion(conversacion_id)
    try:
        r = responder(
            conversacion_id,
            datos.texto,
            current_app.config["AJUSTES"],
            current_app.config["MODELO"],
        )
    except ModeloNoDisponible as e:
        abort(make_response(jsonify(error=str(e)), 503))
    candidato = db.session.get(Candidato, conversacion.candidato_id)
    db.session.refresh(candidato)
    return {
        "respuesta": r.texto,
        "opciones": _opciones(candidato, historial.cargar(conversacion_id)),
        "cerrada": _cerrada(candidato),
    }
