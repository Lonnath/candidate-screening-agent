"""Readable time-slot formatting for the candidate (used by the local model and the API)."""

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def fecha_legible(iso: str, zona: str) -> str:
    """'2026-12-01T10:00-06:00' → 'martes 01/12 a las 10:00' (in the given zone)."""
    inicio = datetime.fromisoformat(iso).astimezone(ZoneInfo(zona))
    return f"{DIAS[inicio.weekday()]} {inicio:%d/%m} a las {inicio:%H:%M}"


def lista_horarios(datos: dict[str, Any]) -> str:
    zona = datos.get("zona_horaria", "UTC")
    return "\n".join(
        f"{h['opcion']}. {fecha_legible(h['inicio'], zona)}" for h in datos.get("horarios", [])
    )
