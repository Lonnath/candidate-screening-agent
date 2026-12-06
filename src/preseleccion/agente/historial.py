"""History persistence: each turn (neutral format) is stored as JSON in `mensaje`."""

from sqlalchemy import select

from ..extensions import db
from ..models import Mensaje
from .mensajes import Turno


def cargar(conversacion_id: int) -> list[Turno]:
    filas = db.session.scalars(
        select(Mensaje).filter_by(conversacion_id=conversacion_id).order_by(Mensaje.id)
    )
    return [Turno.desde_json(m.contenido) for m in filas]


def guardar(conversacion_id: int, turnos: list[Turno]) -> None:
    for t in turnos:
        db.session.add(
            Mensaje(conversacion_id=conversacion_id, rol=t.rol.value, contenido=t.a_json())
        )
    db.session.commit()
