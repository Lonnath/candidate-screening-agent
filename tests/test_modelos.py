"""Model adapters without real services: Ollama simulated with httpx.MockTransport and the
translation of turns to Gemini (without calling the API). Also local model utilities."""

import json

import httpx
import pytest

from preseleccion.agente.mensajes import Llamada, ResultadoHerramienta, Rol, Turno
from preseleccion.agente.modelos.gemini import ModeloGemini, a_contenido
from preseleccion.agente.modelos.local import elegir_horario, responder_duda
from preseleccion.agente.modelos.ollama import ModeloOllama
from preseleccion.agente.puerto import EspecHerramienta, ModeloNoDisponible
from preseleccion.semilla import DESCRIPCION

HERRAMIENTAS = [EspecHerramienta("consultar_requisitos", "Requisitos", {"type": "object"})]
HISTORIAL = [
    Turno.usuario("Hola"),
    Turno(Rol.MODELO, llamadas=(Llamada("consultar_requisitos", {}),)),
    Turno(Rol.HERRAMIENTA, resultados=(ResultadoHerramienta("consultar_requisitos", {"x": 1}),)),
]


def _ollama(respuesta: dict, capturado: list | None = None) -> ModeloOllama:
    def manejar(peticion: httpx.Request) -> httpx.Response:
        if capturado is not None:
            capturado.append(json.loads(peticion.content))
        return httpx.Response(200, json={"message": respuesta})

    cliente = httpx.Client(base_url="http://ollama", transport=httpx.MockTransport(manejar))
    return ModeloOllama("http://ollama", "modelo-prueba", cliente)


def test_ollama_traduce_historial_y_herramientas():
    enviados: list = []
    _ollama({"content": "¡Hola!"}, enviados).siguiente("SISTEMA", HISTORIAL, HERRAMIENTAS)
    cuerpo = enviados[0]
    roles = [m["role"] for m in cuerpo["messages"]]
    assert roles == ["system", "user", "assistant", "tool"]
    assert cuerpo["messages"][0]["content"].startswith("SISTEMA")
    assert cuerpo["messages"][2]["tool_calls"][0]["function"]["name"] == "consultar_requisitos"
    assert cuerpo["messages"][3]["tool_name"] == "consultar_requisitos"
    assert cuerpo["tools"][0]["function"]["name"] == "consultar_requisitos"
    assert cuerpo["stream"] is False


def test_ollama_devuelve_llamadas_de_herramienta():
    turno = _ollama(
        {
            "content": "",
            "tool_calls": [{"function": {"name": "consultar_requisitos", "arguments": {}}}],
        }  # fmt: skip
    ).siguiente("S", HISTORIAL[:1], HERRAMIENTAS)
    assert turno.llamadas == (Llamada("consultar_requisitos", {}),)
    assert turno.texto is None


def test_ollama_rescata_llamada_escrita_como_texto():
    texto = '<tool_call>{"name": "consultar_requisitos", "arguments": "{}"}</tool_call>'
    turno = _ollama({"content": texto}).siguiente("S", HISTORIAL[:1], HERRAMIENTAS)
    assert turno.llamadas[0].nombre == "consultar_requisitos"


def test_ollama_sin_conexion_lanza_modelo_no_disponible():
    def caido(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sin conexión")

    cliente = httpx.Client(base_url="http://ollama", transport=httpx.MockTransport(caido))
    with pytest.raises(ModeloNoDisponible, match="ollama serve"):
        ModeloOllama("http://ollama", "m", cliente).siguiente("S", HISTORIAL[:1], HERRAMIENTAS)


def test_gemini_traduce_turnos_sin_llamar_a_la_api():
    usuario, llamada, resultado = (a_contenido(t) for t in HISTORIAL)
    assert usuario.role == "user" and usuario.parts[0].text == "Hola"
    assert llamada.role == "model" and llamada.parts[0].function_call.name == "consultar_requisitos"
    assert resultado.parts[0].function_response.response == {"x": 1}


def test_gemini_sin_clave_lanza_modelo_no_disponible():
    with pytest.raises(ModeloNoDisponible, match="GEMINI_API_KEY"):
        ModeloGemini(None, "gemini").siguiente("S", HISTORIAL[:1], HERRAMIENTAS)


HORARIOS = {
    "zona_horaria": "America/Mexico_City",
    "horarios": [
        {"opcion": 1, "inicio": "2030-01-07T10:00-06:00"},  # Monday
        {"opcion": 2, "inicio": "2030-01-07T15:00-06:00"},
        {"opcion": 3, "inicio": "2030-01-08T10:00-06:00"},  # Tuesday
    ],
}


@pytest.mark.parametrize(
    ("texto", "opcion"),
    [
        ("2", 2),
        ("Opción 3", 3),
        ("la primera", 1),
        ("el martes a las 10", 3),
        ("a las 3 pm", 2),
        ("a las 10", None),  # Monday and Tuesday: ambiguous
        ("9", None),  # no existe
        ("cuando sea", None),
    ],
)
def test_elegir_horario(texto, opcion):
    elegido = elegir_horario(texto, HORARIOS)
    assert (elegido["opcion"] if elegido else None) == opcion


def test_responder_duda_busca_en_la_descripcion():
    assert "remoto" in responder_duda("¿El trabajo es remoto?", DESCRIPCION)
    assert "No tengo ese dato" in responder_duda("¿Dan bono de transporte?", DESCRIPCION)
