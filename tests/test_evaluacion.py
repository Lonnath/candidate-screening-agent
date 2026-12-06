"""Local model evaluation rules (pure domain, no database)."""

import pytest

from preseleccion.dominio.evaluacion import evaluar
from preseleccion.semilla import PREGUNTAS

PYTHON, SQL, INICIO, INGLES, SALARIO = (p["regla"] for p in PREGUNTAS)


@pytest.mark.parametrize(
    ("texto", "cumple"),
    [
        ("Llevo 4 años programando en Python", True),
        ("2 años", True),
        ("tengo 3", True),
        ("Más de cinco años", True),
        ("un año y medio", False),
        ("Unos 8 meses", False),
        ("No tengo experiencia con Python", False),
        ("Casi dos años", None),
        ("entre 1 y 3 años", None),
        ("Sí, he trabajado con Python", None),
        ("Como 3 años, más o menos", None),
    ],
)
def test_minimo_de_anios(texto, cumple):
    v = evaluar(texto, PYTHON)
    assert v.relacionada and v.cumple is cumple


@pytest.mark.parametrize(
    ("texto", "cumple"),
    [
        ("Sí, uso PostgreSQL a diario", True),
        ("He trabajado con MySQL y SQL Server", True),
        ("claro", True),
        ("No, nunca", False),
        ("No, nunca he trabajado con bases de datos", False),
        ("Un poco de SQL, lo básico", None),
        ("No mucho, pero sí conozco MySQL", None),
    ],
)
def test_si_no(texto, cumple):
    v = evaluar(texto, SQL)
    assert v.relacionada and v.cumple is cumple


@pytest.mark.parametrize(
    ("texto", "cumple"),
    [
        ("De inmediato", True),
        ("Inmediatamente", True),
        ("En dos semanas", True),
        ("Debo dar un mes de preaviso", True),
        ("En 15 días", True),
        ("En dos meses", False),
        ("Depende de la oferta", None),
        ("El próximo mes", None),
    ],
)
def test_plazo_maximo(texto, cumple):
    v = evaluar(texto, INICIO)
    assert v.relacionada and v.cumple is cumple


@pytest.mark.parametrize(
    ("texto", "cumple"),
    [
        ("Intermedio", True),
        ("B2", True),
        ("Avanzado, casi fluido", True),
        ("Básico", False),
        ("No hablo inglés", False),
        ("Entre básico e intermedio", None),
    ],
)
def test_nivel(texto, cumple):
    v = evaluar(texto, INGLES)
    assert v.relacionada and v.cumple is cumple


@pytest.mark.parametrize(
    ("texto", "cumple"),
    [
        ("2000 dólares", True),
        ("USD 2.500", True),
        ("1,8k", True),
        ("30k al año", True),
        ("4000 USD", False),
        ("Entre 2000 y 3500", None),
        ("40000 pesos", None),
        ("Negociable", None),
    ],
)
def test_rango_salarial(texto, cumple):
    v = evaluar(texto, SALARIO)
    assert v.relacionada and v.cumple is cumple


@pytest.mark.parametrize(
    ("texto", "regla"),
    [
        ("Me gusta el fútbol", PYTHON),
        ("¿Cuál es el horario?", SQL),
        ("Hola", INICIO),
        ("Vivo en Lima", INGLES),
        ("Me interesa mucho", SALARIO),
    ],
)
def test_respuestas_sin_relacion(texto, regla):
    assert not evaluar(texto, regla).relacionada


def test_sin_regla_es_dudoso():
    v = evaluar("Sí", None)
    assert v.cumple is None
