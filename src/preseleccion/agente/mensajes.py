"""Provider-independent conversation format.

Each turn has one of three roles:

- `usuario`: what the candidate wrote.
- `modelo`: what the model answered: text for the candidate **or** tool calls.
- `herramienta`: the results of those calls, which go back to the model.

This way the history stored in the `mensaje` table works for any adapter (local, Ollama or
Gemini); each one translates it into its own format. `crudo` stores, when needed, the provider's
original content (Gemini requires its "thought signatures" to be sent back unchanged).
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Rol(StrEnum):
    USUARIO = "usuario"
    MODELO = "modelo"
    HERRAMIENTA = "herramienta"


@dataclass(frozen=True)
class Llamada:
    nombre: str
    argumentos: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ResultadoHerramienta:
    nombre: str
    datos: dict[str, Any]


@dataclass(frozen=True)
class Turno:
    rol: Rol
    texto: str | None = None
    llamadas: tuple[Llamada, ...] = ()
    resultados: tuple[ResultadoHerramienta, ...] = ()
    crudo: dict[str, Any] | None = None  # provider's original content (optional)

    @classmethod
    def usuario(cls, texto: str) -> "Turno":
        return cls(Rol.USUARIO, texto=texto)

    @classmethod
    def respuesta(cls, texto: str) -> "Turno":
        return cls(Rol.MODELO, texto=texto)

    @classmethod
    def llamar(cls, nombre: str, **argumentos: Any) -> "Turno":
        return cls(Rol.MODELO, llamadas=(Llamada(nombre, argumentos),))

    def a_json(self) -> dict[str, Any]:
        datos: dict[str, Any] = {"rol": self.rol.value}
        if self.texto is not None:
            datos["texto"] = self.texto
        if self.llamadas:
            datos["llamadas"] = [
                {"nombre": x.nombre, "argumentos": x.argumentos} for x in self.llamadas
            ]
        if self.resultados:
            datos["resultados"] = [{"nombre": x.nombre, "datos": x.datos} for x in self.resultados]
        if self.crudo is not None:
            datos["crudo"] = self.crudo
        return datos

    @classmethod
    def desde_json(cls, datos: dict[str, Any]) -> "Turno":
        return cls(
            rol=Rol(datos["rol"]),
            texto=datos.get("texto"),
            llamadas=tuple(
                Llamada(x["nombre"], x.get("argumentos") or {}) for x in datos.get("llamadas", [])
            ),
            resultados=tuple(
                ResultadoHerramienta(x["nombre"], x.get("datos") or {})
                for x in datos.get("resultados", [])
            ),
            crudo=datos.get("crudo"),
        )
