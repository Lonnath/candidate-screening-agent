"""Rule-based local model: conducts the interview with no AI, no internet and no cost.

It implements the same port as Gemini and Ollama (`ModeloAgente.siguiente`), so the loop,
tools and persistence are exactly the same. It keeps no state of its own: on each
step it **rebuilds the situation by reading the history** (which questions were recorded, what the
system decided, which slots were offered) and picks the next move:

1. No requirements loaded → calls `consultar_requisitos`.
2. Asks to speak with a person → `escalar_humano`.
3. Question about the opening → answers with the most similar sentence from the description.
4. Answer to the current question → evaluates it with its rule (`dominio/evaluacion.py`) and calls
   `registrar_respuesta`; if no questions are left, `cambiar_estado`.
5. Three off-topic messages in a row → `escalar_humano`.
6. If the candidate advances → `consultar_horarios` and, once they choose, `agendar_entrevista`.

The final decision is not made by this model: `dominio/decision.py` computes it in
`cambiar_estado`.
"""

import re
from collections.abc import Sequence
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from ...dominio.evaluacion import evaluar, normalizar
from ..formato import DIAS, fecha_legible, lista_horarios
from ..mensajes import Llamada, ResultadoHerramienta, Rol, Turno
from ..puerto import EspecHerramienta

ESCALADO = "Gracias. Una persona del equipo revisará tu caso y te contactará pronto."
DESCARTE = (
    "Gracias por tu tiempo y tu interés. Por ahora tu perfil no coincide con los requisitos de "
    "esta vacante; te deseamos mucho éxito en tu búsqueda."
)
FUERA_DE_TEMA_MAX = 3  # on the third message in a row unrelated to the question, it escalates

_HUMANO = re.compile(
    r"\b(hablar con (una |un |alguien|algun)|una persona|un humano|persona real|"
    r"reclutador[a]?|alguien del equipo|asesor[a]?)\b"
)
_SALUDO = re.compile(r"^\W*(hola|buen[oa]s?( dias| tardes| noches)?|hey|saludos|que tal)\b")
_GRACIAS = re.compile(r"\b(gracias|muchas gracias|genial|perfecto|excelente|vale|ok)\b")
_PREGUNTA = re.compile(
    r"\?|^\W*(que|cual(es)?|como|cuant[oa]s?|donde|cuando|hay|se puede|puedo|ofrecen|tienen|"
    r"es (remoto|presencial|hibrido))\b"
)
_DIAS_NORM = [normalizar(d) for d in DIAS]
_ORDINALES = {"primer": 1, "primera": 1, "primero": 1, "segunda": 2, "segundo": 2,
              "tercera": 3, "tercero": 3, "cuarta": 4, "cuarto": 4, "quinta": 5, "quinto": 5,
              "ultima": -1, "ultimo": -1}  # fmt: skip
_SINONIMOS = {
    "sueldo": "salario", "pago": "salario", "paga": "salario", "salarial": "salario",
    "remoto": "modalidad", "presencial": "modalidad", "casa": "modalidad", "oficina": "modalidad",
    "hibrido": "modalidad", "horario": "horario", "horas": "horario", "jornada": "horario",
    "contrato": "contrato", "contratacion": "contrato", "prestaciones": "beneficios",
    "vacaciones": "beneficios", "tecnologias": "stack", "herramientas": "stack",
    "lenguaje": "stack", "framework": "stack", "frameworks": "stack", "pais": "ubicacion",
    "paises": "ubicacion", "donde": "ubicacion", "proceso": "proceso", "etapas": "proceso",
}  # fmt: skip
_VACIAS = {"para", "como", "esta", "este", "esto", "tiene", "tienen", "puedo", "sobre", "cual",
           "cuales", "donde", "cuando", "vacante", "puesto", "trabajo", "empresa", "quiero",
           "saber", "seria", "pregunta", "tengo", "duda", "favor"}  # fmt: skip


def elegir_horario(texto: str, datos: dict[str, Any]) -> dict[str, Any] | None:
    """Interprets the candidate's choice: "2", "opción 2", "la segunda", "el martes a las 10"."""
    horarios = datos.get("horarios", [])
    if not horarios:
        return None
    t = normalizar(texto)
    numero = re.fullmatch(r"\W*(?:(?:la |el )?opcion |la |el |numero |#)?(\d)\W*", t) or re.search(
        r"\b(?:opcion|numero|#)\s*(\d)\b", t
    )
    if numero:
        n = int(numero.group(1))
        return horarios[n - 1] if 1 <= n <= len(horarios) else None
    for palabra, n in _ORDINALES.items():
        if re.search(rf"\b(la |el )?{palabra}\b", t):
            return horarios[n - 1] if n > 0 and n <= len(horarios) else horarios[-1]
    hora = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|h|hrs)?\b", t)
    if not hora:
        return None
    h, m = int(hora.group(1)), int(hora.group(2) or 0)
    if hora.group(3) == "pm" and h < 12:
        h += 12
    zona = ZoneInfo(datos.get("zona_horaria", "UTC"))
    dia = next((i for i, d in enumerate(_DIAS_NORM) if re.search(rf"\b{d}\b", t)), None)
    coinciden = []
    for x in horarios:
        local = datetime.fromisoformat(x["inicio"]).astimezone(zona)
        mismo_dia = dia is None or local.weekday() == dia
        if mismo_dia and local.minute == m and local.hour in {h, h + 12}:
            coinciden.append(x)
    return coinciden[0] if len(coinciden) == 1 else None


def responder_duda(pregunta: str, descripcion: str) -> str:
    """The description sentence sharing the most words with the question (or "no lo sé")."""

    def claves(texto: str) -> set[str]:
        palabras = re.findall(r"[a-z0-9]+", normalizar(texto))
        return {_SINONIMOS.get(p, p) for p in palabras if len(p) > 3 and p not in _VACIAS} | {
            _SINONIMOS[p] for p in palabras if p in _SINONIMOS
        }

    buscadas = claves(pregunta)
    frases = [f.strip(" -•\t") for f in re.split(r"\n+|(?<=\.)\s+", descripcion) if f.strip()]
    mejor, puntos = "", 0
    for frase in frases:
        comunes = len(buscadas & claves(frase))
        if comunes > puntos:
            mejor, puntos = frase, comunes
    if not puntos:
        return (
            "No tengo ese dato en la descripción de la vacante; "
            "puedes preguntarlo en la entrevista."
        )
    return mejor if mejor.endswith(".") else f"{mejor}."


class _Lectura:
    """What is known about the conversation, rebuilt from the history."""

    def __init__(self, historial: Sequence[Turno]) -> None:
        self.historial = list(historial)
        self.requisitos: dict[str, Any] | None = None
        self.registradas: dict[int, bool | None] = {}
        self.decision: str | None = None
        self.escalado = False
        self.horarios: dict[str, Any] | None = None
        self.entrevista: dict[str, Any] | None = None
        self.ancla = 0  # index from which the current question is counted
        self.pares: list[tuple[int, Llamada, ResultadoHerramienta]] = []

        anterior: Turno | None = None
        for i, turno in enumerate(self.historial):
            if turno.rol is Rol.HERRAMIENTA and anterior is not None:
                for llamada, resultado in zip(anterior.llamadas, turno.resultados, strict=False):
                    self.pares.append((i, llamada, resultado))
                    self._anotar(i, llamada, resultado)
            anterior = turno

        usuarios = [i for i, t in enumerate(self.historial) if t.rol is Rol.USUARIO]
        self.i_usuario = usuarios[-1] if usuarios else -1
        self.mensaje = (self.historial[self.i_usuario].texto or "") if usuarios else ""

    def _anotar(self, i: int, llamada: Llamada, r: ResultadoHerramienta) -> None:
        if "error" in r.datos:
            return
        match llamada.nombre:
            case "consultar_requisitos":
                self.requisitos = r.datos
                self.ancla = i
            case "registrar_respuesta":
                self.registradas[int(llamada.argumentos["pregunta_id"])] = llamada.argumentos.get(
                    "cumple"
                )
                self.ancla = i
            case "cambiar_estado":
                self.decision = r.datos.get("resultado")
            case "escalar_humano":
                self.escalado = True
            case "consultar_horarios":
                self.horarios = r.datos
            case "agendar_entrevista":
                self.entrevista = r.datos

    @property
    def preguntas(self) -> list[dict[str, Any]]:
        return (self.requisitos or {}).get("preguntas", [])

    def pendiente(self) -> dict[str, Any] | None:
        return next((p for p in self.preguntas if p["pregunta_id"] not in self.registradas), None)

    def ya_se_pregunto(self) -> bool:
        """Was there model text after the anchor? (= the current question was already asked)."""
        return any(t.rol is Rol.MODELO and t.texto for t in self.historial[self.ancla :])

    def es_primer_contacto(self) -> bool:
        return not any(t.rol is Rol.MODELO and t.texto for t in self.historial)

    def fuera_de_tema_previos(self) -> int:
        """Candidate messages after the current question, excluding the current one and doubts."""
        hecha = next(
            (
                i
                for i in range(self.ancla, len(self.historial))
                if self.historial[i].rol is Rol.MODELO and self.historial[i].texto
            ),
            None,
        )
        if hecha is None:
            return 0
        return sum(
            1
            for t in self.historial[hecha + 1 : self.i_usuario]
            if t.rol is Rol.USUARIO and not _PREGUNTA.search(normalizar(t.texto or ""))
        )

    def ultimo_par(self) -> tuple[Llamada, ResultadoHerramienta] | None:
        if self.pares and self.pares[-1][0] == len(self.historial) - 1:
            return self.pares[-1][1], self.pares[-1][2]
        return None

    def agendar_fallo_en_este_paso(self) -> bool:
        return any(
            i > self.i_usuario and ll.nombre == "agendar_entrevista" and "error" in r.datos
            for i, ll, r in self.pares
        )


class ModeloLocal:
    nombre = "local"

    def siguiente(
        self, sistema: str, historial: Sequence[Turno], herramientas: Sequence[EspecHerramienta]
    ) -> Turno:
        lectura = _Lectura(historial)
        par = lectura.ultimo_par()
        if par is not None and par[0].nombre != "consultar_requisitos":
            return self._tras_herramienta(lectura, *par)
        if lectura.requisitos is None:
            return Turno.llamar("consultar_requisitos")
        return self._atender(lectura)

    # --- after running a tool ------------------------------------------------------------------

    def _tras_herramienta(self, x: _Lectura, llamada: Llamada, r: ResultadoHerramienta) -> Turno:
        error = r.datos.get("error")
        match llamada.nombre:
            case "escalar_humano":
                return Turno.respuesta(ESCALADO)
            case "registrar_respuesta" if error:
                return Turno.llamar("escalar_humano", motivo=f"No se pudo registrar: {error}")
            case "registrar_respuesta":
                siguiente = x.pendiente()
                if siguiente is None:
                    return Turno.llamar("cambiar_estado", propuesta=self._propuesta(x))
                return Turno.respuesta(f"Gracias. {siguiente['texto']}")
            case "cambiar_estado" if error:
                return Turno.llamar("escalar_humano", motivo=f"Fallo al decidir: {error}")
            case "cambiar_estado":
                if r.datos["resultado"] == "avanza":
                    return Turno.llamar("consultar_horarios")
                return Turno.respuesta(DESCARTE if r.datos["resultado"] == "descarta" else ESCALADO)
            case "consultar_horarios" if error:
                return Turno.llamar("escalar_humano", motivo=f"Sin horarios de entrevista: {error}")
            case "consultar_horarios":
                previo = (
                    "Ese horario ya no está disponible. "
                    if x.agendar_fallo_en_este_paso()
                    else "¡Excelente! Tu perfil avanza a la entrevista. "
                )
                return Turno.respuesta(
                    f"{previo}Elige un horario ({r.datos['duracion_min']} min, hora de "
                    f"{r.datos['zona_horaria']}):\n{lista_horarios(r.datos)}\n"
                    "Responde con el número de la opción."
                )
            case "agendar_entrevista" if error:
                return Turno.llamar("consultar_horarios")
            case "agendar_entrevista":
                cuando = fecha_legible(r.datos["inicio"], r.datos["zona_horaria"])
                return Turno.respuesta(
                    f"Listo: tu entrevista quedó agendada para el {cuando} "
                    f"(hora de {r.datos['zona_horaria']}). ¡Te esperamos!"
                )
        return Turno.respuesta("¿Me lo repites, por favor?")

    @staticmethod
    def _propuesta(x: _Lectura) -> str:
        valores = list(x.registradas.values())
        if any(v is None for v in valores):
            return "escala"
        return "avanza" if all(valores) else "descarta"

    # --- on a candidate message ----------------------------------------------------------------

    def _atender(self, x: _Lectura) -> Turno:
        t = normalizar(x.mensaje)
        if _HUMANO.search(t) and not x.escalado:
            return Turno.llamar(
                "escalar_humano", motivo="El candidato pidió hablar con una persona"
            )
        if x.escalado or x.decision == "escala":
            return Turno.respuesta(
                "Tu caso ya lo tiene una persona del equipo; te contactará pronto."
            )
        if x.decision == "descarta":
            return Turno.respuesta(
                "Gracias por escribir. El proceso para esta vacante ya terminó para tu perfil."
            )
        if x.decision == "avanza":
            return self._agendar(x, t)

        pregunta = x.pendiente()
        if pregunta is None:  # everything answered but no decision (e.g. an earlier failure)
            return Turno.llamar("cambiar_estado", propuesta=self._propuesta(x))

        vacante = (x.requisitos or {}).get("vacante", {})
        duda = bool(_PREGUNTA.search(t))
        if not x.ya_se_pregunto():
            partes = []
            if x.es_primer_contacto():
                partes.append(
                    "¡Hola! Soy el asistente de reclutamiento de la vacante "
                    f"{vacante.get('titulo')}. "
                    f"Te haré {len(x.preguntas)} preguntas breves sobre tu perfil."
                )
            if duda and not _SALUDO.fullmatch(t.strip()):
                partes.append(responder_duda(x.mensaje, vacante.get("descripcion", "")))
            partes.append(pregunta["texto"])
            return Turno.respuesta("\n\n".join(partes))

        veredicto = evaluar(x.mensaje, pregunta.get("regla"))
        if duda and not veredicto.relacionada:
            respuesta = responder_duda(x.mensaje, vacante.get("descripcion", ""))
            return Turno.respuesta(f"{respuesta}\n\nRetomando: {pregunta['texto']}")
        if veredicto.relacionada:
            return Turno.llamar(
                "registrar_respuesta",
                pregunta_id=pregunta["pregunta_id"],
                texto=x.mensaje,
                cumple=veredicto.cumple,
                justificacion=veredicto.justificacion,
            )
        if x.fuera_de_tema_previos() + 1 >= FUERA_DE_TEMA_MAX:
            return Turno.llamar(
                "escalar_humano", motivo="El candidato se salió del tema varias veces"
            )
        if _GRACIAS.search(t) or _SALUDO.match(t):
            return Turno.respuesta(f"¡Con gusto! {pregunta['texto']}")
        return Turno.respuesta(
            f"Disculpa, no logré entender tu respuesta. Me enfoco en tu postulación: "
            f"{pregunta['texto']}"
        )

    def _agendar(self, x: _Lectura, t: str) -> Turno:
        if x.entrevista:
            cuando = fecha_legible(x.entrevista["inicio"], x.entrevista["zona_horaria"])
            return Turno.respuesta(
                f"Tu entrevista ya está agendada para el {cuando}. ¡Te esperamos!"
            )
        if x.horarios is None:
            return Turno.llamar("consultar_horarios")
        elegido = elegir_horario(x.mensaje, x.horarios)
        if elegido is not None:
            return Turno.llamar("agendar_entrevista", inicio=elegido["inicio"])
        return Turno.respuesta(
            "Para agendar, elige uno de estos horarios (responde con el número):\n"
            f"{lista_horarios(x.horarios)}"
        )
