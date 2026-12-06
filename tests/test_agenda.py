"""Interview slots and time validation (pure domain)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from preseleccion.dominio.agenda import Agenda, HorarioInvalido, huecos_libres, validar_horario

AGENDA = Agenda.desde_json(
    {"dias": [0, 1, 2, 3, 4], "franjas": [["10:00", "12:00"]]}, 45, "America/Mexico_City"
)
LUNES = date(2030, 1, 7)


def _h(dia: date, hora: int, minuto: int = 0) -> datetime:
    return datetime(dia.year, dia.month, dia.day, hora, minuto, tzinfo=AGENDA.zona)


def test_inicios_del_dia_respetan_la_franja_y_la_duracion():
    assert AGENDA.inicios_del_dia(LUNES) == [_h(LUNES, 10), _h(LUNES, 10, 45)]  # 11:30 no cabe


def test_fin_de_semana_no_tiene_horarios():
    assert AGENDA.inicios_del_dia(LUNES + timedelta(days=5)) == []


def test_huecos_saltan_los_ocupados_y_la_anticipacion():
    ahora = _h(LUNES, 8)  # with 12 h of notice, Monday is no longer offered
    ocupada = (_h(LUNES + timedelta(days=1), 10), _h(LUNES + timedelta(days=1), 10, 45))
    huecos = huecos_libres(AGENDA, [ocupada], ahora, cantidad=3)
    martes = LUNES + timedelta(days=1)
    assert huecos == [_h(martes, 10, 45), _h(martes + timedelta(days=1), 10),
                      _h(martes + timedelta(days=1), 10, 45)]  # fmt: skip


def test_contiene_solo_inicios_exactos_de_la_agenda():
    assert AGENDA.contiene(_h(LUNES, 10, 45).astimezone(UTC))
    assert not AGENDA.contiene(_h(LUNES, 10, 30))
    assert not AGENDA.contiene(_h(LUNES, 15))


def test_validar_horario():
    ahora = datetime(2030, 1, 1, tzinfo=UTC)
    assert validar_horario(_h(LUNES, 10), timedelta(minutes=45), ahora) == _h(LUNES, 10, 45)
    with pytest.raises(HorarioInvalido):
        validar_horario(datetime(2030, 1, 7, 10), timedelta(minutes=45), ahora)  # no zone
    with pytest.raises(HorarioInvalido):
        validar_horario(_h(LUNES, 10), timedelta(minutes=45), _h(LUNES, 11))  # past
