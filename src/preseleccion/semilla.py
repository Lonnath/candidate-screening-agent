"""Sample opening: Python Backend Developer.

`flask --app preseleccion sembrar` creates or updates it (idempotent: looks it up by title and
updates the questions by their order, without deleting existing answers).

Sample values: the salary range (USD 1,500–2,500 per month), the time zone and the
interview schedule.
"""

from sqlalchemy import select

from .extensions import db
from .models import PreguntaFiltro, Vacante

TITULO = "Desarrollador backend Python"

DESCRIPCION = """\
Modalidad: remoto, para personas que vivan en Latinoamérica.
Stack: Python en el backend y bases de datos SQL (PostgreSQL).
Requisitos: al menos 2 años de experiencia con Python, experiencia con bases de datos SQL y disponibilidad para empezar en 30 días o menos.
Deseable: inglés intermedio.
Proceso: preguntas breves por este chat y, si avanzas, una entrevista por videollamada de 45 minutos.\
"""

PREGUNTAS = [
    {
        "texto": "¿Cuántos años de experiencia tienes programando con Python?",
        "criterio": "Al menos 2 años de experiencia con Python",
        "regla": {"tipo": "minimo", "valor": 2, "unidad": "anios", "palabras": ["python"]},
        "eliminatoria": True,
    },
    {
        "texto": "¿Has trabajado con bases de datos SQL, por ejemplo PostgreSQL?",
        "criterio": "Ha trabajado con bases de datos SQL (PostgreSQL, MySQL u otra)",
        "regla": {
            "tipo": "si_no",
            "esperado": True,
            "palabras": [
                "sql",
                "postgres",
                "postgresql",
                "mysql",
                "sql server",
                "oracle",
                "sqlite",
                "mariadb",
            ],
        },  # fmt: skip
        "eliminatoria": True,
    },
    {
        "texto": "Si te seleccionamos, ¿en cuánto tiempo podrías empezar?",
        "criterio": "Puede empezar en 30 días o menos",
        "regla": {"tipo": "maximo", "valor": 30, "unidad": "dias"},
        "eliminatoria": True,
    },
    {
        "texto": "¿Cuál es tu nivel de inglés?",
        "criterio": "Inglés intermedio o superior",
        "regla": {"tipo": "nivel", "minimo": "intermedio"},
        "eliminatoria": False,
    },
    {
        "texto": "¿Cuál es tu expectativa salarial mensual en dólares (USD)?",
        "criterio": "Expectativa dentro del rango de la vacante (USD 1.500–2.500 mensuales)",
        "regla": {"tipo": "rango", "min": 1500, "max": 2500},
        "eliminatoria": False,
    },
]

AGENDA = {"dias": [0, 1, 2, 3, 4], "franjas": [["10:00", "13:00"], ["15:00", "17:00"]]}


def sembrar() -> Vacante:
    vacante = db.session.scalar(select(Vacante).filter_by(titulo=TITULO)) or Vacante(titulo=TITULO)
    vacante.descripcion = DESCRIPCION
    vacante.activa = True
    vacante.entrevistador = "Equipo de reclutamiento"
    vacante.zona_horaria = "America/Mexico_City"
    vacante.duracion_entrevista_min = 45
    vacante.agenda = AGENDA
    vacante.sueldo_min, vacante.sueldo_max, vacante.moneda = 1500, 2500, "USD"
    db.session.add(vacante)
    db.session.flush()

    existentes = {p.orden: p for p in vacante.preguntas}
    for orden, datos in enumerate(PREGUNTAS, start=1):
        pregunta = existentes.get(orden) or PreguntaFiltro(vacante_id=vacante.id, orden=orden)
        for campo, valor in datos.items():
            setattr(pregunta, campo, valor)
        db.session.add(pregunta)
    db.session.commit()
    db.session.refresh(vacante)
    return vacante
