"""Complete conversations with the local model, against PostgreSQL (API → agent → tools).

They cover the four candidate types from the evaluations (meets, does not meet, ambiguous and
off-topic), scheduling without double bookings, the privacy of the candidate API and the panel.
"""

from preseleccion.extensions import db
from preseleccion.models import Candidato, Entrevista, EstadoCandidato

CUMPLE = ["Hola", "Tengo 4 años con Python", "Sí, uso PostgreSQL", "En dos semanas",
          "Intermedio", "2000 dólares"]  # fmt: skip


def _postular(cliente, nombre="Ana") -> int:
    vacante = cliente.get("/vacantes").get_json()[0]
    r = cliente.post("/candidatos", json={"vacante_id": vacante["id"], "nombre": nombre})
    assert r.status_code == 201
    return r.get_json()["conversacion_id"]


def _conversar(cliente, conversacion_id: int, mensajes: list[str]) -> dict:
    respuesta = {}
    for texto in mensajes:
        r = cliente.post(f"/conversaciones/{conversacion_id}/mensajes", json={"texto": texto})
        assert r.status_code == 200, r.get_json()
        respuesta = r.get_json()
    return respuesta


def _estado(conversacion_id: int) -> EstadoCandidato:
    db.session.expire_all()
    return db.session.get(Candidato, conversacion_id).estado


def test_candidato_que_cumple_avanza_y_agenda(cliente):
    cid = _postular(cliente)
    r = _conversar(cliente, cid, CUMPLE)
    assert _estado(cid) is EstadoCandidato.AVANZA
    assert "Elige un horario" in r["respuesta"] and len(r["opciones"]) == 5
    assert not r["cerrada"]

    r = _conversar(cliente, cid, [r["opciones"][1]["valor"]])
    assert "agendada" in r["respuesta"] and r["cerrada"] and r["opciones"] == []
    assert db.session.query(Entrevista).count() == 1


def test_candidato_que_no_cumple_una_eliminatoria_se_descarta(cliente):
    cid = _postular(cliente)
    r = _conversar(cliente, cid, ["Hola", "Unos 8 meses", "Sí, MySQL", "De inmediato",
                                  "Avanzado", "1800"])  # fmt: skip
    assert _estado(cid) is EstadoCandidato.DESCARTADO
    assert r["cerrada"] and "8 meses" not in r["respuesta"]  # reasons are not given


def test_respuesta_ambigua_escala_en_lugar_de_descartar(cliente):
    cid = _postular(cliente)
    _conversar(cliente, cid, ["Hola", "Casi dos años", "Sí", "En 15 días", "B2", "2200"])
    assert _estado(cid) is EstadoCandidato.ESCALADO


def test_fuera_de_tema_tres_veces_escala(cliente):
    cid = _postular(cliente)
    r = _conversar(cliente, cid, ["Hola", "Me gusta el fútbol", "¿Viste el partido?", "jaja"])
    # The second one is a question (not off-topic): it escalates on the third unrelated
    # message that is not a doubt.
    assert _estado(cid) is EstadoCandidato.EN_CONVERSACION
    r = _conversar(cliente, cid, ["Tengo hambre"])
    assert _estado(cid) is EstadoCandidato.ESCALADO
    assert "persona del equipo" in r["respuesta"]


def test_pedir_hablar_con_una_persona_escala(cliente):
    cid = _postular(cliente)
    _conversar(cliente, cid, ["Hola", "Prefiero hablar con una persona"])
    assert _estado(cid) is EstadoCandidato.ESCALADO


def test_duda_sobre_la_vacante_se_responde_y_retoma_la_pregunta(cliente):
    cid = _postular(cliente)
    r = _conversar(cliente, cid, ["Hola", "¿El trabajo es remoto?"])
    assert "remoto" in r["respuesta"] and "Retomando" in r["respuesta"]
    assert _estado(cid) is EstadoCandidato.EN_CONVERSACION


def test_la_api_del_candidato_no_expone_evaluaciones_ni_herramientas(cliente):
    cid = _postular(cliente)
    r = _conversar(cliente, cid, CUMPLE)
    assert set(r) == {"respuesta", "opciones", "cerrada"}
    vista = cliente.get(f"/conversaciones/{cid}").get_json()
    texto = str(vista)
    for interno in ("cumple", "justificacion", "criterio", "regla", "registrar_respuesta",
                    "pregunta_id", "eliminatoria"):  # fmt: skip
        assert interno not in texto
    assert {m["rol"] for m in vista["mensajes"]} == {"candidato", "agente"}


def test_no_hay_dobles_reservas(cliente):
    a, b = _postular(cliente, "Ana"), _postular(cliente, "Beto")
    _conversar(cliente, a, CUMPLE)
    r_b = _conversar(cliente, b, CUMPLE)
    _conversar(cliente, a, ["Opción 1"])
    # B saw the same option 1 before A took it: when choosing it, another list is offered.
    r = _conversar(cliente, b, [r_b["opciones"][0]["valor"]])
    assert "ya no está disponible" in r["respuesta"]
    assert r["opciones"][0]["texto"] != r_b["opciones"][0]["texto"]
    assert db.session.query(Entrevista).count() == 1


def test_mensaje_vacio_devuelve_422_y_conversacion_inexistente_404(cliente):
    assert cliente.post("/conversaciones/1/mensajes", json={"texto": ""}).status_code == 422
    r = cliente.post("/conversaciones/999/mensajes", json={"texto": "Hola"})
    assert r.status_code == 404 and "error" in r.get_json()


def test_modelo_no_disponible_devuelve_503(app, cliente):
    from preseleccion.agente.puerto import ModeloNoDisponible

    class Caido:
        nombre = "caido"

        def siguiente(self, *_):
            raise ModeloNoDisponible("sin modelo")

    cid = _postular(cliente)
    original = app.config["MODELO"]
    app.config["MODELO"] = Caido()
    try:
        r = cliente.post(f"/conversaciones/{cid}/mensajes", json={"texto": "Hola"})
    finally:
        app.config["MODELO"] = original
    assert r.status_code == 503 and r.get_json()["error"] == "sin modelo"


def test_panel_resumen_detalle_decision_humana_y_eliminar(cliente):
    cid = _postular(cliente)
    _conversar(cliente, cid, ["Hola", "Casi dos años", "Sí", "En 15 días", "B2", "2200"])

    resumen = cliente.get("/panel/resumen").get_json()
    assert resumen["por_estado"]["escalado"] == 1 and resumen["total"] == 1

    [fila] = cliente.get("/panel/candidatos?estado=escalado").get_json()
    assert fila["respondidas"] == 5 and fila["ultima_decision"]["resultado"] == "escala"

    detalle = cliente.get(f"/panel/candidatos/{fila['id']}").get_json()
    assert detalle["respuestas"][0]["cumple"] is None  # "casi dos años" was left uncertain
    assert any(e["tipo"] == "herramienta" for e in detalle["conversacion"])

    r = cliente.post(
        f"/panel/candidatos/{fila['id']}/decision",
        json={"resultado": "avanza", "motivo": "Revisé su perfil: 1 año y 11 meses, suficiente"},
    )
    assert r.get_json()["estado"] == "avanza"
    detalle = cliente.get(f"/panel/candidatos/{fila['id']}").get_json()
    assert detalle["decisiones"][-1]["origen"] == "humano"

    assert cliente.delete(f"/panel/candidatos/{fila['id']}").status_code == 204
    assert cliente.get("/panel/candidatos").get_json() == []


def test_panel_entrevistas_y_vacantes(cliente):
    cid = _postular(cliente)
    _conversar(cliente, cid, [*CUMPLE, "1"])
    [entrevista] = cliente.get("/panel/entrevistas").get_json()
    assert entrevista["nombre"] == "Ana" and entrevista["inicio"]
    [vacante] = cliente.get("/panel/vacantes").get_json()
    assert len(vacante["preguntas"]) == 5 and vacante["preguntas"][0]["regla"]["tipo"] == "minimo"


def test_salud_informa_el_modelo(cliente):
    assert cliente.get("/salud").get_json() == {"status": "ok", "modelo": "local"}
