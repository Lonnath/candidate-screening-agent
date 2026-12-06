"""Openings CRUD for the recruiter panel: list, view, create, edit, activate and delete.

An opening includes its screening questions (with the rule used by the local model) and its
interview schedule. Everything coming in is validated with Pydantic before touching the database:

- each rule according to its type (the same ones `dominio/evaluacion.py` understands);
- the time zone (must exist in the IANA database, e.g. "America/Mexico_City");
- the schedule: days 0–6 (0 = Monday) and "HH:MM" slots that do not overlap and fit at
  least one interview of the given duration (otherwise there would never be slots to offer).

To preserve history:

- an opening with applications is not deleted (409): it is deactivated and stops receiving
  candidates;
- when editing, a question that already has answers cannot be removed (409), only edited.
  Questions are identified by `id`; those arriving without `id` are new. Order follows the list.
"""

from datetime import time
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import Blueprint, abort, jsonify
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from sqlalchemy import func, select

from ..extensions import db
from ..models import Candidato, PreguntaFiltro, Respuesta, Vacante
from .routes import validar

bp = Blueprint("vacantes", __name__, url_prefix="/panel/vacantes")


# Required texts: whitespace is trimmed and they cannot end up empty.
Texto60 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Texto200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Texto500 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Texto5000 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Palabras = Annotated[list[Texto60], Field(default_factory=list, max_length=30)]
Moneda = Annotated[  # three-letter ISO 4217 code; " usd " → "USD" before validating
    str,
    BeforeValidator(lambda s: s.strip().upper() if isinstance(s, str) else s),
    StringConstraints(pattern=r"^[A-Z]{3}$"),
]


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- Rules (one per type; "tipo" decides which one applies) --------------------------------


class ReglaMinimo(_Estricto):
    tipo: Literal["minimo"]
    valor: float = Field(gt=0, le=100)
    unidad: Literal["anios", "dias"] = "anios"
    palabras: Palabras  # words showing the answer is on topic ("python")


class ReglaMaximo(_Estricto):
    tipo: Literal["maximo"]
    valor: float = Field(gt=0, le=3650)
    unidad: Literal["anios", "dias"] = "dias"


class ReglaSiNo(_Estricto):
    tipo: Literal["si_no"]
    esperado: bool = True
    palabras: Palabras  # mentions that count as "yes" ("postgresql", "mysql")


class ReglaNivel(_Estricto):
    tipo: Literal["nivel"]
    minimo: Literal["basico", "intermedio", "avanzado"]


class ReglaRango(_Estricto):
    tipo: Literal["rango"]
    min: float = Field(ge=0)
    max: float = Field(gt=0)

    @model_validator(mode="after")
    def _orden(self) -> "ReglaRango":
        if self.min >= self.max:
            raise ValueError("El mínimo del rango debe ser menor que el máximo")
        return self


Regla = Annotated[
    ReglaMinimo | ReglaMaximo | ReglaSiNo | ReglaNivel | ReglaRango, Field(discriminator="tipo")
]


class PreguntaEntrada(_Estricto):
    id: int | None = None  # None = new question
    texto: Texto500
    criterio: Texto500
    eliminatoria: bool = False
    regla: Regla | None = None  # without a rule, the local model always evaluates it as uncertain


# --- Schedule and opening ----------------------------------------------------------------------


def _hora(valor: str) -> time:
    try:
        return time.fromisoformat(valor)
    except ValueError:
        raise ValueError(f"Hora inválida: {valor!r} (formato HH:MM)") from None


def _minutos(t: time) -> int:
    return t.hour * 60 + t.minute


class AgendaEntrada(_Estricto):
    dias: list[Annotated[int, Field(ge=0, le=6)]] = Field(min_length=1)
    franjas: list[tuple[str, str]] = Field(min_length=1, max_length=6)

    @field_validator("dias")
    @classmethod
    def _dias(cls, dias: list[int]) -> list[int]:
        return sorted(set(dias))

    @field_validator("franjas")
    @classmethod
    def _franjas(cls, franjas: list[tuple[str, str]]) -> list[tuple[str, str]]:
        horas = sorted((_hora(a), _hora(b)) for a, b in franjas)
        for desde, hasta in horas:
            if desde >= hasta:
                raise ValueError(f"La franja {desde:%H:%M}–{hasta:%H:%M} termina antes de empezar")
        for (_, fin), (inicio, _) in zip(horas, horas[1:], strict=False):
            if inicio < fin:
                raise ValueError("Las franjas no pueden solaparse")
        return [(f"{a:%H:%M}", f"{b:%H:%M}") for a, b in horas]


class VacanteEntrada(_Estricto):
    titulo: Texto200
    descripcion: Texto5000
    activa: bool = True
    entrevistador: Texto200
    zona_horaria: str
    duracion_entrevista_min: int = Field(ge=15, le=240)
    agenda: AgendaEntrada
    # Monthly salary offered; optional (null = not published). ISO 4217 currency: USD, MXN, COP…
    sueldo_min: int | None = Field(default=None, ge=0, le=10_000_000)
    sueldo_max: int | None = Field(default=None, gt=0, le=10_000_000)
    moneda: Moneda = "USD"
    preguntas: list[PreguntaEntrada] = Field(min_length=1, max_length=15)

    @field_validator("zona_horaria")
    @classmethod
    def _zona(cls, zona: str) -> str:
        try:
            ZoneInfo(zona)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"Zona horaria desconocida: {zona!r}") from None
        return zona

    @model_validator(mode="after")
    def _coherencia(self) -> "VacanteEntrada":
        largo = max(_minutos(_hora(b)) - _minutos(_hora(a)) for a, b in self.agenda.franjas)
        if largo < self.duracion_entrevista_min:
            raise ValueError(
                f"Ninguna franja de la agenda alcanza para una entrevista de "
                f"{self.duracion_entrevista_min} minutos"
            )
        minimo, maximo = self.sueldo_min, self.sueldo_max
        if minimo is not None and maximo is not None and minimo > maximo:
            raise ValueError("El sueldo mínimo no puede ser mayor que el máximo")
        ids = [p.id for p in self.preguntas if p.id is not None]
        if len(ids) != len(set(ids)):
            raise ValueError("Hay preguntas repetidas")
        return self


class CambioEstado(_Estricto):
    activa: bool


# --- Answers -------------------------------------------------------------------------------


def _vacante(id_: int) -> Vacante:
    v = db.session.get(Vacante, id_)
    if v is None:
        abort(404, "Vacante no encontrada")
    return v


def _postulaciones(ids: list[int]) -> dict[int, int]:
    return dict(
        db.session.execute(
            select(Candidato.vacante_id, func.count())
            .where(Candidato.vacante_id.in_(ids))
            .group_by(Candidato.vacante_id)
        ).all()
    )


def _json(v: Vacante, postulaciones: int) -> dict[str, Any]:
    return {
        "id": v.id,
        "titulo": v.titulo,
        "descripcion": v.descripcion,
        "activa": v.activa,
        "entrevistador": v.entrevistador,
        "zona_horaria": v.zona_horaria,
        "duracion_entrevista_min": v.duracion_entrevista_min,
        "agenda": v.agenda,
        "sueldo_min": v.sueldo_min,
        "sueldo_max": v.sueldo_max,
        "moneda": v.moneda,
        "postulaciones": postulaciones,
        "preguntas": [
            {
                "id": p.id,
                "orden": p.orden,
                "texto": p.texto,
                "criterio": p.criterio,
                "regla": p.regla,
                "eliminatoria": p.eliminatoria,
            }
            for p in sorted(v.preguntas, key=lambda p: p.orden)
        ],
    }


def _detalle(v: Vacante) -> dict[str, Any]:
    return _json(v, _postulaciones([v.id]).get(v.id, 0))


def _titulo_libre(titulo: str, excepto: int | None = None) -> None:
    consulta = select(Vacante.id).where(func.lower(Vacante.titulo) == titulo.lower())
    if excepto is not None:
        consulta = consulta.where(Vacante.id != excepto)
    if db.session.scalar(consulta) is not None:
        abort(409, f"Ya existe una vacante con el título «{titulo}»")


def _aplicar(v: Vacante, datos: VacanteEntrada) -> None:
    v.titulo = datos.titulo
    v.descripcion = datos.descripcion
    v.activa = datos.activa
    v.entrevistador = datos.entrevistador
    v.zona_horaria = datos.zona_horaria
    v.duracion_entrevista_min = datos.duracion_entrevista_min
    v.agenda = datos.agenda.model_dump()
    v.agenda["franjas"] = [list(f) for f in datos.agenda.franjas]
    v.sueldo_min, v.sueldo_max, v.moneda = datos.sueldo_min, datos.sueldo_max, datos.moneda

    existentes = {p.id: p for p in v.preguntas}
    enviadas = {p.id for p in datos.preguntas if p.id is not None}
    if ajenas := enviadas - existentes.keys():
        abort(422, f"Las preguntas {sorted(ajenas)} no pertenecen a esta vacante")

    quitar = [p for pid, p in existentes.items() if pid not in enviadas]
    if quitar:
        con_respuestas = set(
            db.session.scalars(
                select(Respuesta.pregunta_id).where(
                    Respuesta.pregunta_id.in_([p.id for p in quitar])
                )
            )
        )
        if con_respuestas:
            textos = [f"«{existentes[i].texto}»" for i in sorted(con_respuestas)]
            abort(
                409,
                f"No se puede quitar {', '.join(textos)}: ya tiene respuestas de candidatos. "
                "Puedes editarla en lugar de quitarla.",
            )
        for p in quitar:
            v.preguntas.remove(p)
            db.session.delete(p)

    for orden, entrada in enumerate(datos.preguntas, start=1):
        p = existentes[entrada.id] if entrada.id is not None else PreguntaFiltro(vacante=v)
        p.orden = orden
        p.texto = entrada.texto
        p.criterio = entrada.criterio
        p.eliminatoria = entrada.eliminatoria
        p.regla = entrada.regla.model_dump() if entrada.regla else None
        db.session.add(p)


# --- Routes --------------------------------------------------------------------------------


@bp.get("")
def listar():
    filas = db.session.scalars(select(Vacante).order_by(Vacante.activa.desc(), Vacante.id)).all()
    conteo = _postulaciones([v.id for v in filas])
    return jsonify([_json(v, conteo.get(v.id, 0)) for v in filas])


@bp.get("/<int:id_>")
def ver(id_: int):
    return _detalle(_vacante(id_))


@bp.post("")
def crear():
    datos = validar(VacanteEntrada)
    if any(p.id is not None for p in datos.preguntas):
        abort(422, "Una vacante nueva no puede traer preguntas existentes (quita los id)")
    _titulo_libre(datos.titulo)
    v = Vacante()
    db.session.add(v)
    _aplicar(v, datos)
    db.session.commit()
    return _detalle(v), 201


@bp.put("/<int:id_>")
def editar(id_: int):
    datos = validar(VacanteEntrada)
    v = _vacante(id_)
    _titulo_libre(datos.titulo, excepto=v.id)
    _aplicar(v, datos)
    db.session.commit()
    db.session.refresh(v)
    return _detalle(v)


@bp.patch("/<int:id_>")
def cambiar_estado(id_: int):
    """Activate or deactivate: an inactive opening does not receive new applications."""
    datos = validar(CambioEstado)
    v = _vacante(id_)
    v.activa = datos.activa
    db.session.commit()
    return _detalle(v)


@bp.delete("/<int:id_>")
def eliminar(id_: int):
    v = _vacante(id_)
    if n := _postulaciones([v.id]).get(v.id, 0):
        abort(
            409,
            f"La vacante tiene {n} postulación(es) y no se puede eliminar sin perder su historial. "
            "Desactívala para que deje de recibir candidatos.",
        )
    for p in list(v.preguntas):
        db.session.delete(p)
    db.session.delete(v)
    db.session.commit()
    return "", 204
