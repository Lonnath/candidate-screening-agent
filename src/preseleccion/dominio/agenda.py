"""Interview slots: validation and free-slot calculation. Pure logic (no DB or Flask).

The real guarantee against double bookings is the EXCLUDE constraint in PostgreSQL
(see `models.Entrevista`); here the rules that do not depend on the database are validated and
the slots offered to the candidate are computed.

Each opening's schedule is stored as JSON:

    {"dias": [0, 1, 2, 3, 4], "franjas": [["10:00", "13:00"], ["15:00", "17:00"]]}

`dias` follows `date.weekday()` (0 = Monday). Each slot is a range [start, end) in the opening's
time zone; within it interviews start every `duracion` minutes.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo


class HorarioInvalido(ValueError):
    pass


@dataclass(frozen=True)
class Agenda:
    dias: frozenset[int]
    franjas: tuple[tuple[time, time], ...]
    duracion: timedelta
    zona: ZoneInfo

    @classmethod
    def desde_json(cls, datos: dict[str, Any], duracion_min: int, zona: str) -> "Agenda":
        return cls(
            dias=frozenset(int(d) for d in datos.get("dias", [])),
            franjas=tuple(
                (time.fromisoformat(a), time.fromisoformat(b)) for a, b in datos.get("franjas", [])
            ),
            duracion=timedelta(minutes=duracion_min),
            zona=ZoneInfo(zona),
        )

    def inicios_del_dia(self, dia: date) -> list[datetime]:
        if dia.weekday() not in self.dias:
            return []
        inicios: list[datetime] = []
        for desde, hasta in sorted(self.franjas):
            actual = datetime.combine(dia, desde, tzinfo=self.zona)
            limite = datetime.combine(dia, hasta, tzinfo=self.zona)
            while actual + self.duracion <= limite:
                inicios.append(actual)
                actual += self.duracion
        return inicios

    def contiene(self, inicio: datetime) -> bool:
        """True if `inicio` is exactly one of the schedule's slots."""
        local = inicio.astimezone(self.zona)
        return local in self.inicios_del_dia(local.date())


def validar_horario(inicio: datetime, duracion: timedelta, ahora: datetime) -> datetime:
    """Returns the end of the interview or raises `HorarioInvalido`."""
    if inicio.tzinfo is None:
        raise HorarioInvalido("La fecha de inicio debe incluir zona horaria")
    if inicio <= ahora:
        raise HorarioInvalido("La entrevista debe agendarse en el futuro")
    if duracion <= timedelta(0):
        raise HorarioInvalido("La duración debe ser positiva")
    return inicio + duracion


def huecos_libres(
    agenda: Agenda,
    ocupadas: list[tuple[datetime, datetime]],
    ahora: datetime,
    cantidad: int = 5,
    anticipacion: timedelta = timedelta(hours=12),
    dias_max: int = 21,
) -> list[datetime]:
    """The next `cantidad` free start times, from `ahora + anticipacion` on."""
    desde = ahora + anticipacion
    dia = desde.astimezone(agenda.zona).date()
    huecos: list[datetime] = []
    for _ in range(dias_max):
        for inicio in agenda.inicios_del_dia(dia):
            fin = inicio + agenda.duracion
            if inicio >= desde and not any(inicio < b and a < fin for a, b in ocupadas):
                huecos.append(inicio)
                if len(huecos) == cantidad:
                    return huecos
        dia += timedelta(days=1)
    return huecos
