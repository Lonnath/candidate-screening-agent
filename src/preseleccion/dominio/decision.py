"""Explicit rules to decide whether a candidate advances, is rejected or is escalated.

The model evaluates each answer separately (met / not met / uncertain) against the question's
criterion. The final decision is made by these rules, not by the model.
"""

from dataclasses import dataclass
from enum import StrEnum


class Resultado(StrEnum):
    AVANZA = "avanza"
    DESCARTA = "descarta"
    ESCALA = "escala"


@dataclass(frozen=True)
class Requisito:
    pregunta_id: int
    eliminatoria: bool


@dataclass(frozen=True)
class Evaluacion:
    pregunta_id: int
    cumple: bool | None  # None = uncertain


@dataclass(frozen=True)
class Decision:
    resultado: Resultado
    motivos: list[str]


def decidir(requisitos: list[Requisito], evaluaciones: list[Evaluacion]) -> Decision:
    """Applies the rules in this order:

    1. If any answer is missing or uncertain → ESCALA (never reject with doubts).
    2. If any knockout question is not met → DESCARTA.
    3. Otherwise → AVANZA (unmet nice-to-have questions are kept as informational reasons).
    """
    if not requisitos:
        return Decision(Resultado.ESCALA, ["La vacante no tiene preguntas de filtro definidas"])

    por_pregunta = {e.pregunta_id: e for e in evaluaciones}

    faltantes = [r.pregunta_id for r in requisitos if r.pregunta_id not in por_pregunta]
    dudosas = [
        r.pregunta_id
        for r in requisitos
        if r.pregunta_id in por_pregunta and por_pregunta[r.pregunta_id].cumple is None
    ]
    if faltantes or dudosas:
        motivos = []
        if faltantes:
            motivos.append(f"Preguntas sin respuesta: {faltantes}")
        if dudosas:
            motivos.append(f"Respuestas dudosas: {dudosas}")
        return Decision(Resultado.ESCALA, motivos)

    eliminatorias_fallidas = [
        r.pregunta_id
        for r in requisitos
        if r.eliminatoria and por_pregunta[r.pregunta_id].cumple is False
    ]
    if eliminatorias_fallidas:
        return Decision(
            Resultado.DESCARTA, [f"No cumple preguntas eliminatorias: {eliminatorias_fallidas}"]
        )

    deseables_fallidas = [
        r.pregunta_id
        for r in requisitos
        if not r.eliminatoria and por_pregunta[r.pregunta_id].cumple is False
    ]
    motivos = ["Cumple todas las preguntas eliminatorias"]
    if deseables_fallidas:
        motivos.append(f"No cumple preguntas no eliminatorias: {deseables_fallidas}")
    return Decision(Resultado.AVANZA, motivos)
