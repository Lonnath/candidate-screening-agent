"""Openings CRUD of the panel (api/vacantes.py), against PostgreSQL.

They cover input validation (rules, time zone, schedule), editing questions without losing
answers, history protection on delete, and that a new opening works end to end with the
local agent.
"""

import copy

import pytest

from preseleccion.extensions import db
from preseleccion.models import PreguntaFiltro, Respuesta

NUEVA = {
    "titulo": "Diseñador UX",
    "descripcion": "Modalidad: híbrido.\nRequisitos: 3 años de experiencia en diseño.",
    "entrevistador": "Laura (diseño)",
    "zona_horaria": "America/Bogota",
    "duracion_entrevista_min": 30,
    "agenda": {"dias": [3, 1, 1], "franjas": [["15:00", "17:00"], ["09:00", "11:30"]]},
    "preguntas": [
        {
            "texto": "¿Cuántos años de experiencia tienes en diseño de producto?",
            "criterio": "Al menos 3 años en diseño",
            "eliminatoria": True,
            "regla": {"tipo": "minimo", "valor": 3, "unidad": "anios", "palabras": ["diseño"]},
        },
        {
            "texto": "¿Has usado Figma?",
            "criterio": "Usa Figma",
            "regla": {"tipo": "si_no", "palabras": ["figma"]},
        },
    ],
}


def _crear(cliente, **cambios) -> dict:
    datos = copy.deepcopy(NUEVA) | cambios
    r = cliente.post("/panel/vacantes", json=datos)
    assert r.status_code == 201, r.get_json()
    return r.get_json()


def _para_editar(v: dict) -> dict:
    """The opening as returned by the API, in the format PUT accepts."""
    campos = ("titulo", "descripcion", "activa", "entrevistador", "zona_horaria",
              "duracion_entrevista_min", "agenda")  # fmt: skip
    datos = {c: v[c] for c in campos}
    datos["preguntas"] = [
        {k: p[k] for k in ("id", "texto", "criterio", "eliminatoria", "regla")}
        for p in v["preguntas"]
    ]
    return datos


def test_lista_la_vacante_de_ejemplo_con_sus_postulaciones(cliente):
    vacantes = cliente.get("/panel/vacantes").get_json()
    assert len(vacantes) == 1
    assert vacantes[0]["postulaciones"] == 0 and len(vacantes[0]["preguntas"]) == 5


def test_crear_normaliza_la_agenda_y_publica_la_vacante(cliente):
    v = _crear(cliente)
    assert v["agenda"] == {"dias": [1, 3], "franjas": [["09:00", "11:30"], ["15:00", "17:00"]]}
    assert [p["orden"] for p in v["preguntas"]] == [1, 2]
    assert v["preguntas"][1]["regla"] == {"tipo": "si_no", "esperado": True, "palabras": ["figma"]}
    publicas = {x["titulo"] for x in cliente.get("/vacantes").get_json()}
    assert "Diseñador UX" in publicas
    assert cliente.get(f"/panel/vacantes/{v['id']}").get_json()["titulo"] == "Diseñador UX"


@pytest.mark.parametrize(
    ("cambio", "mensaje"),
    [
        ({"zona_horaria": "Marte/Olympus"}, "Zona horaria desconocida"),
        ({"duracion_entrevista_min": 180}, "Ninguna franja"),
        (
            {"agenda": {"dias": [0], "franjas": [["10:00", "12:00"], ["11:00", "13:00"]]}},
            "solaparse",
        ),
        ({"agenda": {"dias": [0], "franjas": [["12:00", "10:00"]]}}, "termina antes"),
        ({"agenda": {"dias": [7], "franjas": [["10:00", "12:00"]]}}, "less than or equal"),
        ({"preguntas": []}, "at least 1"),
        ({"titulo": "   "}, "at least 1"),
    ],
)
def test_crear_rechaza_datos_invalidos(cliente, cambio, mensaje):
    r = cliente.post("/panel/vacantes", json=copy.deepcopy(NUEVA) | cambio)
    assert r.status_code == 422
    assert any(mensaje in d["msg"] for d in r.get_json()["detalle"]), r.get_json()


def test_crear_rechaza_reglas_invalidas(cliente):
    datos = copy.deepcopy(NUEVA)
    datos["preguntas"][0]["regla"] = {"tipo": "rango", "min": 3000, "max": 1000}
    assert cliente.post("/panel/vacantes", json=datos).status_code == 422
    datos["preguntas"][0]["regla"] = {"tipo": "adivinar"}
    assert cliente.post("/panel/vacantes", json=datos).status_code == 422
    datos["preguntas"][0]["regla"] = {"tipo": "nivel", "minimo": "experto"}
    assert cliente.post("/panel/vacantes", json=datos).status_code == 422


def test_titulo_repetido_da_409(cliente):
    _crear(cliente)
    r = cliente.post("/panel/vacantes", json=copy.deepcopy(NUEVA) | {"titulo": "diseñador ux"})
    assert r.status_code == 409 and "Ya existe" in r.get_json()["error"]


def test_editar_conserva_ids_agrega_quita_y_reordena(cliente):
    v = _crear(cliente)
    datos = _para_editar(v)
    primera, segunda = datos["preguntas"]
    primera["texto"] = "¿Cuántos años llevas diseñando?"
    nueva = {"texto": "¿Tienes portafolio?", "criterio": "Comparte portafolio", "regla": None}
    datos["preguntas"] = [nueva, primera]  # the second one is removed and the new one goes first

    r = cliente.put(f"/panel/vacantes/{v['id']}", json=datos)
    assert r.status_code == 200, r.get_json()
    preguntas = r.get_json()["preguntas"]
    assert [p["texto"] for p in preguntas] == [
        "¿Tienes portafolio?",
        "¿Cuántos años llevas diseñando?",
    ]
    assert preguntas[1]["id"] == primera["id"]  # same question, edited
    assert db.session.get(PreguntaFiltro, segunda["id"]) is None


def test_no_se_quita_una_pregunta_con_respuestas(cliente):
    v = _crear(cliente)
    c = cliente.post("/candidatos", json={"vacante_id": v["id"]}).get_json()
    pregunta = v["preguntas"][1]
    db.session.add(Respuesta(candidato_id=c["candidato_id"], pregunta_id=pregunta["id"],
                             texto="Sí", cumple=True, justificacion="ok"))  # fmt: skip
    db.session.commit()

    datos = _para_editar(v)
    datos["preguntas"] = datos["preguntas"][:1]
    r = cliente.put(f"/panel/vacantes/{v['id']}", json=datos)
    assert r.status_code == 409 and "ya tiene respuestas" in r.get_json()["error"]


def test_editar_rechaza_preguntas_de_otra_vacante(cliente):
    v = _crear(cliente)
    ajena = cliente.get("/panel/vacantes").get_json()[0]["preguntas"][0]["id"]  # from the seed
    datos = _para_editar(v)
    datos["preguntas"][0]["id"] = ajena
    assert cliente.put(f"/panel/vacantes/{v['id']}", json=datos).status_code == 422


def test_desactivar_oculta_la_vacante_y_cierra_postulaciones(cliente):
    v = _crear(cliente)
    r = cliente.patch(f"/panel/vacantes/{v['id']}", json={"activa": False})
    assert r.status_code == 200 and r.get_json()["activa"] is False
    assert v["id"] not in {x["id"] for x in cliente.get("/vacantes").get_json()}
    assert cliente.post("/candidatos", json={"vacante_id": v["id"]}).status_code == 404


def test_eliminar_sin_postulaciones_y_proteger_las_que_tienen(cliente):
    v = _crear(cliente)
    assert cliente.delete(f"/panel/vacantes/{v['id']}").status_code == 204
    assert cliente.get(f"/panel/vacantes/{v['id']}").status_code == 404

    semilla = cliente.get("/panel/vacantes").get_json()[0]
    cliente.post("/candidatos", json={"vacante_id": semilla["id"]})
    r = cliente.delete(f"/panel/vacantes/{semilla['id']}")
    assert r.status_code == 409 and "Desactívala" in r.get_json()["error"]


def test_una_vacante_nueva_funciona_con_el_agente(cliente):
    v = _crear(cliente)
    conversacion = cliente.post("/candidatos", json={"vacante_id": v["id"]}).get_json()
    cid = conversacion["conversacion_id"]
    r = cliente.post(f"/conversaciones/{cid}/mensajes", json={"texto": "Hola"}).get_json()
    assert "diseño de producto" in r["respuesta"]
    r = cliente.post(f"/conversaciones/{cid}/mensajes", json={"texto": "Tengo 5 años"}).get_json()
    assert "Figma" in r["respuesta"]


# --- Salary ------------------------------------------------------------------------------


def test_sueldo_de_la_vacante_se_guarda_y_se_publica(cliente):
    v = _crear(cliente, sueldo_min=2000, sueldo_max=3500, moneda=" cop ")
    assert (v["sueldo_min"], v["sueldo_max"], v["moneda"]) == (2000, 3500, "COP")
    publica = next(x for x in cliente.get("/vacantes").get_json() if x["id"] == v["id"])
    assert (publica["sueldo_min"], publica["sueldo_max"], publica["moneda"]) == (2000, 3500, "COP")
    sin_sueldo = _crear(cliente, titulo="Sin sueldo publicado")
    assert sin_sueldo["sueldo_min"] is None and sin_sueldo["moneda"] == "USD"


@pytest.mark.parametrize(
    ("cambio", "mensaje"),
    [
        ({"sueldo_min": 3000, "sueldo_max": 1000}, "mínimo no puede ser mayor"),
        ({"sueldo_min": -5}, "greater than or equal"),
        ({"moneda": "dolares"}, "pattern"),
    ],
)
def test_sueldo_invalido_da_422(cliente, cambio, mensaje):
    r = cliente.post("/panel/vacantes", json=copy.deepcopy(NUEVA) | cambio)
    assert r.status_code == 422
    assert any(mensaje in d["msg"] for d in r.get_json()["detalle"]), r.get_json()


@pytest.mark.parametrize(
    ("deseado", "comparacion"),
    [(1800, "dentro"), (1500, "dentro"), (3000, "por_encima"), (900, "por_debajo")],
)
def test_sueldo_deseado_se_compara_con_el_de_la_vacante(cliente, deseado, comparacion):
    semilla = cliente.get("/panel/vacantes").get_json()[0]  # USD 1.500–2.500
    r = cliente.post("/candidatos", json={"vacante_id": semilla["id"], "sueldo_deseado": deseado})
    assert r.status_code == 201
    fila = cliente.get("/panel/candidatos").get_json()[0]
    assert fila["sueldo"] == {"deseado": deseado, "moneda": "USD", "min": 1500, "max": 2500,
                              "comparacion": comparacion}  # fmt: skip
    detalle = cliente.get(f"/panel/candidatos/{r.get_json()['candidato_id']}").get_json()
    assert detalle["sueldo"]["comparacion"] == comparacion


def test_sueldo_deseado_es_opcional_y_no_negativo(cliente):
    v = _crear(cliente)  # no published salary
    r = cliente.post("/candidatos", json={"vacante_id": v["id"], "sueldo_deseado": 2000})
    fila = cliente.get("/panel/candidatos").get_json()[0]
    assert fila["sueldo"]["comparacion"] is None  # nothing to compare against
    r = cliente.post("/candidatos", json={"vacante_id": v["id"]})
    assert r.status_code == 201
    assert cliente.get("/panel/candidatos").get_json()[0]["sueldo"] is None
    r = cliente.post("/candidatos", json={"vacante_id": v["id"], "sueldo_deseado": -1})
    assert r.status_code == 422
