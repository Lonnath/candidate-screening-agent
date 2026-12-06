from preseleccion.dominio.decision import Evaluacion, Requisito, Resultado, decidir

REQS = [Requisito(1, eliminatoria=True), Requisito(2, eliminatoria=False)]


def test_avanza_si_cumple_todo():
    d = decidir(REQS, [Evaluacion(1, True), Evaluacion(2, True)])
    assert d.resultado is Resultado.AVANZA


def test_avanza_aunque_falle_una_no_eliminatoria():
    d = decidir(REQS, [Evaluacion(1, True), Evaluacion(2, False)])
    assert d.resultado is Resultado.AVANZA
    assert len(d.motivos) == 2


def test_descarta_si_falla_eliminatoria():
    d = decidir(REQS, [Evaluacion(1, False), Evaluacion(2, True)])
    assert d.resultado is Resultado.DESCARTA


def test_escala_si_hay_dudas():
    d = decidir(REQS, [Evaluacion(1, None), Evaluacion(2, True)])
    assert d.resultado is Resultado.ESCALA


def test_escala_si_falta_informacion_aunque_falle_eliminatoria():
    d = decidir(REQS, [Evaluacion(1, False)])
    assert d.resultado is Resultado.ESCALA


def test_escala_si_la_vacante_no_tiene_preguntas():
    assert decidir([], []).resultado is Resultado.ESCALA
