"""Agent loop: message → model → tool calls → final answer.

It does not know which model is behind it: it takes any `ModeloAgente` (local, Ollama or Gemini).
"""

from dataclasses import dataclass, field

from ..config import Settings
from ..extensions import db
from ..models import Conversacion
from ..prompts import cargar_prompt
from ..tools import Contexto, ejecutar, especificaciones
from . import historial
from .mensajes import ResultadoHerramienta, Rol, Turno
from .puerto import ModeloAgente

MENSAJE_ESCALADO = "Voy a pasar tu caso a una persona del equipo, que te contactará pronto."


@dataclass
class RespuestaAgente:
    texto: str
    herramientas_usadas: list[str] = field(default_factory=list)
    # Tool results from this step (the API uses them to offer time-slot buttons).
    resultados: list[ResultadoHerramienta] = field(default_factory=list)


def responder(
    conversacion_id: int, texto_usuario: str, settings: Settings, modelo: ModeloAgente
) -> RespuestaAgente:
    conversacion = db.session.get(Conversacion, conversacion_id)
    if conversacion is None:
        raise LookupError(f"Conversación {conversacion_id} no existe")

    ctx = Contexto(conversacion.candidato_id, settings.horarios_ofrecidos)
    sistema = cargar_prompt("sistema")
    herramientas = especificaciones()
    anteriores = historial.cargar(conversacion_id)
    nuevos = [Turno.usuario(texto_usuario)]
    usadas: list[str] = []
    resultados: list[ResultadoHerramienta] = []

    try:
        for _ in range(settings.max_pasos_herramientas):
            turno = modelo.siguiente(sistema, anteriores + nuevos, herramientas)
            nuevos.append(turno)
            if not turno.llamadas:
                if not (turno.texto or "").strip():
                    break  # empty response: escalated below
                historial.guardar(conversacion_id, nuevos)
                return RespuestaAgente(turno.texto or "", usadas, resultados)

            paso = []
            for llamada in turno.llamadas:
                usadas.append(llamada.nombre)
                datos = ejecutar(llamada.nombre, llamada.argumentos, ctx)
                paso.append(ResultadoHerramienta(llamada.nombre, datos))
            resultados += paso
            nuevos.append(Turno(Rol.HERRAMIENTA, resultados=tuple(paso)))
    except Exception:
        # The model failed halfway: what was done is saved (the tools already acted)
        # so the history reflects reality, and the error bubbles up to the API.
        if len(nuevos) > 1:
            historial.guardar(conversacion_id, nuevos)
        raise

    # Step limit reached or empty response: when in doubt, escalate to a human.
    ejecutar("escalar_humano", {"motivo": "El agente no pudo completar la respuesta"}, ctx)
    nuevos.append(Turno.respuesta(MENSAJE_ESCALADO))
    historial.guardar(conversacion_id, nuevos)
    return RespuestaAgente(MENSAJE_ESCALADO, [*usadas, "escalar_humano"], resultados)
