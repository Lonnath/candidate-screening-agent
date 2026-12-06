"""API tests that do not need a database (input validation)."""

from preseleccion import create_app
from preseleccion.config import Settings


def _app():
    return create_app(Settings(database_url="sqlite:///:memory:", modelo_lenguaje="local"))


def test_health():
    respuesta = _app().test_client().get("/health")
    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"status": "ok"}


def test_mensaje_vacio_devuelve_422():
    respuesta = _app().test_client().post("/conversaciones/1/mensajes", json={"texto": ""})
    assert respuesta.status_code == 422
    assert respuesta.get_json()["error"] == "Entrada inválida"


def test_decision_humana_invalida_devuelve_422_antes_de_tocar_la_base():
    r = _app().test_client().post("/panel/candidatos/1/decision", json={"resultado": "quizas"})
    assert r.status_code == 422
