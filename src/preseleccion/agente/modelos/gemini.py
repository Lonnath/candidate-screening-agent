"""`ModeloAgente` port adapter using the Gemini API (`google-genai`).

Translates the neutral history into `types.Content` and declares the tools with their JSON Schema.
When Gemini answers, its original content is stored in `Turno.crudo`: recent models attach
"thought signatures" to their calls and require receiving them unchanged in the next step.

Requires GEMINI_API_KEY. Without a key, `siguiente` raises `ModeloNoDisponible` (API returns 503).
"""

from collections.abc import Sequence
from functools import cached_property

from google import genai
from google.genai import errors, types

from ..mensajes import Llamada, Rol, Turno
from ..puerto import EspecHerramienta, ModeloNoDisponible


def a_contenido(t: Turno) -> types.Content:
    if t.crudo and "gemini" in t.crudo:
        return types.Content.model_validate(t.crudo["gemini"])
    if t.rol is Rol.USUARIO:
        return types.Content(role="user", parts=[types.Part.from_text(text=t.texto or "")])
    if t.rol is Rol.MODELO:
        partes = [types.Part.from_text(text=t.texto)] if t.texto else []
        partes += [
            types.Part.from_function_call(name=x.nombre, args=x.argumentos) for x in t.llamadas
        ]
        return types.Content(role="model", parts=partes)
    return types.Content(
        role="user",
        parts=[
            types.Part.from_function_response(name=r.nombre, response=r.datos) for r in t.resultados
        ],
    )


class ModeloGemini:
    nombre = "gemini"

    def __init__(self, api_key: str | None, modelo: str) -> None:
        self._api_key = api_key
        self._modelo = modelo

    @cached_property
    def _cliente(self) -> genai.Client:
        if not self._api_key:
            raise ModeloNoDisponible("Falta GEMINI_API_KEY en las variables de entorno")
        return genai.Client(api_key=self._api_key)

    def siguiente(
        self, sistema: str, historial: Sequence[Turno], herramientas: Sequence[EspecHerramienta]
    ) -> Turno:
        config = types.GenerateContentConfig(
            system_instruction=sistema,
            tools=[
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=h.nombre,
                            description=h.descripcion,
                            parameters_json_schema=h.parametros,
                        )
                        for h in herramientas
                    ]
                )
            ],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        try:
            r = self._cliente.models.generate_content(
                model=self._modelo, contents=[a_contenido(t) for t in historial], config=config
            )
        except errors.APIError as e:
            raise ModeloNoDisponible(f"Gemini respondió con error: {e}") from e

        contenido = r.candidates[0].content if r.candidates else None
        if contenido is None:
            return Turno.respuesta("")
        crudo = {"gemini": contenido.model_dump(mode="json", exclude_none=True)}
        llamadas = tuple(Llamada(f.name or "", dict(f.args or {})) for f in r.function_calls or [])
        if llamadas:
            return Turno(Rol.MODELO, llamadas=llamadas, crudo=crudo)
        texto = "".join(p.text for p in contenido.parts or [] if p.text and not p.thought)
        return Turno(Rol.MODELO, texto=texto, crudo=crudo)
