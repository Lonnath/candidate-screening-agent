"""Evaluates an answer against its screening question's rule, without an LLM.

Each question stores an explicit rule (JSON in `pregunta_filtro.regla`). This function applies it
to the candidate's text and says whether it is **met**, **not met** or **uncertain** (None), and
whether the answer is related to the question. Used by the local model; with Gemini or Ollama the
evaluation is done by the model reading the natural-language `criterio`.

Rule types:

    {"tipo": "minimo", "valor": 2, "unidad": "anios"}        amount ≥ value (years of experience)
    {"tipo": "maximo", "valor": 30, "unidad": "dias"}        time frame ≤ value (days to start)
    {"tipo": "si_no", "esperado": true, "palabras": [...]}   affirmative or negative answer
    {"tipo": "nivel", "minimo": "intermedio"}                 basic < intermediate < advanced
    {"tipo": "rango", "min": 1500, "max": 2500}              monthly amount within the range

When in doubt (approximations, ranges crossing the limit, "depende", "más o menos"), the
result is None: the decision rule escalates to a person instead of rejecting.
"""

import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Veredicto:
    relacionada: bool  # the answer is on the question's topic
    cumple: bool | None  # None = uncertain
    justificacion: str


def normalizar(texto: str) -> str:
    """Lowercase and without accents: "Sí, 2 AÑOS" → "si, 2 anos"."""
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")


# --- Common signals ---------------------------------------------------------------------------

_DUDA = re.compile(
    r"\b(mas o menos|depende|no se|no estoy segur[oa]|quizas?|tal vez|a veces|creo que|"
    r"aproximadamente|como unos?|algo asi|no recuerdo|un poco|regular)\b"
)
_NEGACION = re.compile(r"\b(no|nunca|jamas|ningun[oa]?|nada|tampoco|cero)\b")
_AFIRMACION = re.compile(
    r"\b(si|claro|por supuesto|obvio|correcto|afirmativo|exacto|desde luego|tengo|he trabajado|"
    r"trabajo|trabaje|manejo|uso|utilizo|he usado|conozco|domino|cuento con|sin problema)\b"
)

_PALABRAS_NUMERO = {
    "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15,
    "veinte": 20, "treinta": 30, "par": 2, "medio": 0.5,
}  # fmt: skip
_NUM = r"(\d+(?:[.,]\d+)?|" + "|".join(_PALABRAS_NUMERO) + r")"
_UNIDADES = {"ano": 365, "anos": 365, "mes": 30, "meses": 30, "semana": 7, "semanas": 7,
             "dia": 1, "dias": 1}  # fmt: skip
_CANTIDAD = re.compile(
    r"(?:(?P<mod>mas de|menos de|casi|al menos|por lo menos|minimo|cerca de)\s+)?"
    r"(?:\bun\s+)?\b" + _NUM + r"(?: de)?\s+(?P<unidad>anos?|mes(?:es)?|semanas?|dias?)"
    r"(?P<medio> y medio)?\b"
)
_ENTRE = re.compile(
    r"\bentre\s+" + _NUM + r"\s+(?:y|a)\s+\b" + _NUM + r"\s+(anos?|mes(?:es)?|semanas?|dias?)"
)


def _numero(texto: str) -> float:
    if texto in _PALABRAS_NUMERO:
        return float(_PALABRAS_NUMERO[texto])
    return float(texto.replace(",", "."))


@dataclass(frozen=True)
class _Intervalo:
    """Amount expressed in days as an interval [low, high] (exact if low == high)."""

    bajo: float
    alto: float
    aproximada: bool = False


def _cantidades(t: str) -> list[_Intervalo]:
    resultado: list[_Intervalo] = []
    for m in _ENTRE.finditer(t):
        factor = _UNIDADES[m.group(3)]
        resultado.append(_Intervalo(_numero(m.group(1)) * factor, _numero(m.group(2)) * factor))
    if resultado:
        return resultado
    for m in _CANTIDAD.finditer(t):
        valor = _numero(m.group(2)) + (0.5 if m.group("medio") else 0)
        dias = valor * _UNIDADES[m.group("unidad")]
        mod = m.group("mod")
        if mod == "mas de":
            resultado.append(_Intervalo(dias + 1e-6, math.inf))
        elif mod in {"al menos", "por lo menos", "minimo"}:
            resultado.append(_Intervalo(dias, math.inf))
        elif mod == "menos de":
            resultado.append(_Intervalo(0, dias - 1e-6))
        elif mod in {"casi", "cerca de"}:
            resultado.append(_Intervalo(dias * 0.8, dias, aproximada=True))
        else:
            resultado.append(_Intervalo(dias, dias))
    return resultado


def _comparar(intervalos: list[_Intervalo], limite: float, minimo: bool) -> bool | None:
    """True if the whole interval meets it, False if none does, None if it crosses the limit."""
    if any(i.aproximada for i in intervalos):
        return None
    bajo = min(i.bajo for i in intervalos)
    alto = max(i.alto for i in intervalos)
    if minimo:
        return True if bajo >= limite else False if alto < limite else None
    return True if alto <= limite else False if bajo > limite else None


def _fmt(dias: float, unidad: str) -> str:
    if unidad == "anios":
        return f"{dias / 365:g} años"
    return f"{dias:g} días"


# --- Rules ----------------------------------------------------------------------------------


def _minimo(t: str, regla: dict[str, Any]) -> Veredicto:
    unidad = regla.get("unidad", "anios")
    factor = 365 if unidad == "anios" else 1
    limite = regla["valor"] * factor
    intervalos = _cantidades(t)
    if not intervalos:
        # A bare number ("3", "tengo 3") is read in the question's unit.
        sueltos = re.findall(r"\b(\d+(?:[.,]\d+)?)\b", t)
        if len(sueltos) == 1 and _numero(sueltos[0]) < 50:
            valor = _numero(sueltos[0]) * factor
            intervalos = [_Intervalo(valor, valor)]
    if intervalos:
        cumple = None if _DUDA.search(t) else _comparar(intervalos, limite, minimo=True)
        texto = {True: "alcanza", False: "no alcanza", None: "no permite asegurar"}[cumple]
        return Veredicto(
            True, cumple, f"Indica una cantidad que {texto} el mínimo de {_fmt(limite, unidad)}"
        )
    # Without an amount: it only counts as an answer if it is on topic (or a bare "sí"/"no").
    palabras = [normalizar(p) for p in regla.get("palabras", [])] + ["experiencia"]
    menciona = any(re.search(rf"\b{re.escape(p)}\b", t) for p in palabras)
    if _NEGACION.search(t) and (menciona or re.fullmatch(r"\W*(no|ninguna|nada|cero)\W*", t)):
        return Veredicto(True, False, "Indica que no tiene esa experiencia")
    if menciona or re.match(r"^\W*(si|claro)\b", t):
        return Veredicto(True, None, "Responde, pero sin precisar cuánto tiempo")
    return Veredicto(False, None, "La respuesta no habla de la experiencia pedida")


_INMEDIATO = re.compile(
    r"\b(inmediat\w*|de inmediato|ya mismo|ahora mismo|desde ya|desde hoy|hoy|manana|"
    r"cuando sea|esta semana|ya estoy disponible|disponible ya|cuando quieran|lo antes posible)\b"
)
_PROXIMA_SEMANA = re.compile(r"\b(la proxima semana|la otra semana|la semana que viene)\b")
_PROXIMO_MES = re.compile(r"\b(el proximo mes|el mes que viene|el otro mes)\b")


def _maximo(t: str, regla: dict[str, Any]) -> Veredicto:
    limite = regla["valor"] * (365 if regla.get("unidad") == "anios" else 1)
    intervalos = _cantidades(t)
    if _INMEDIATO.search(t):
        intervalos.append(_Intervalo(0, 7))
    if _PROXIMA_SEMANA.search(t):
        intervalos.append(_Intervalo(7, 14))
    if _PROXIMO_MES.search(t):
        intervalos.append(_Intervalo(28, 60))
    if intervalos:
        cumple = None if _DUDA.search(t) else _comparar(intervalos, limite, minimo=False)
        texto = {True: "dentro", False: "fuera", None: "sin precisar si está dentro"}[cumple]
        return Veredicto(True, cumple, f"Plazo indicado {texto} del máximo de {limite:g} días")
    if _DUDA.search(t):
        return Veredicto(True, None, "No precisa cuándo podría empezar")
    return Veredicto(False, None, "La respuesta no indica un plazo")


def _si_no(t: str, regla: dict[str, Any]) -> Veredicto:
    esperado = bool(regla.get("esperado", True))
    palabras = [normalizar(p) for p in regla.get("palabras", [])]
    # "nunca he trabajado con…" is not an affirmation: negated words are removed.
    sin_negadas = re.sub(r"\b(no|nunca|jamas|tampoco)(\s+\w+){1,3}", " ", t)
    menciona = [p for p in palabras if re.search(rf"\b{re.escape(p)}\b", sin_negadas)]
    afirma = bool(_AFIRMACION.search(sin_negadas)) or bool(menciona)
    niega = bool(_NEGACION.search(t))
    if _DUDA.search(t) and (afirma or niega or menciona):
        return Veredicto(True, None, "Respuesta con matices o dudas")
    if afirma and niega:
        return Veredicto(True, None, "Respuesta mixta (afirma y niega)")
    if afirma:
        detalle = f" (menciona {', '.join(menciona)})" if menciona else ""
        return Veredicto(True, esperado, f"Responde que sí{detalle}")
    if niega:
        return Veredicto(True, not esperado, "Responde que no")
    if _DUDA.search(t):
        return Veredicto(True, None, "No está seguro")
    return Veredicto(False, None, "La respuesta no contesta sí o no")


_NIVELES = {
    "basico": (1, r"\b(basico|a1|a2|elemental|principiante)\b"),
    "intermedio": (2, r"\b(intermedio|b1|b2|conversacional|medio)\b"),
    "avanzado": (3, r"\b(avanzado|c1|c2|fluido|fluidez|nativo|bilingue|profesional)\b"),
}
_SIN_NIVEL = re.compile(
    r"\b(no (hablo|manejo|tengo|se)( nada de)? ingles|nada de ingles|no lo hablo|cero)\b"
)


def _nivel(t: str, regla: dict[str, Any]) -> Veredicto:
    minimo = _NIVELES[regla.get("minimo", "intermedio")][0]
    encontrados = [n for n, (_, patron) in _NIVELES.items() if re.search(patron, t)]
    if encontrados:
        valores = [_NIVELES[n][0] for n in encontrados]
        if min(valores) >= minimo:
            cumple: bool | None = True
        elif max(valores) < minimo:
            cumple = False
        else:
            cumple = None
        if cumple is not None and _DUDA.search(t):
            cumple = None
        return Veredicto(True, cumple, f"Nivel indicado: {' / '.join(encontrados)}")
    if _SIN_NIVEL.search(t):
        return Veredicto(True, False, "Indica que no tiene ese conocimiento")
    if _DUDA.search(t):
        return Veredicto(True, None, "No precisa su nivel")
    return Veredicto(False, None, "La respuesta no indica un nivel")


_MONTO = re.compile(r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(k|mil)?\b")
_ANUAL = re.compile(r"\b(anual(es)?|al ano|por ano|anuales)\b")
_OTRA_MONEDA = re.compile(r"\b(pesos|mxn|cop|soles|pen|clp|ars|euros?|eur)\b")
_NEGOCIABLE = re.compile(r"\b(negociable|a convenir|lo que (ofrezcan|paguen)|segun la oferta)\b")


def _monto(numero: str, sufijo: str | None) -> float:
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", numero):  # 2.500 or 2,500 → thousands
        valor = float(re.sub(r"[.,]", "", numero))
    else:
        valor = float(numero.replace(",", "."))
    return valor * 1000 if sufijo else valor


def _rango(t: str, regla: dict[str, Any]) -> Veredicto:
    minimo, maximo = regla["min"], regla["max"]
    montos = [_monto(n, s) for n, s in _MONTO.findall(t)]
    montos = [m for m in montos if m >= 100]  # discards "2 años", "3 opciones"…
    if _ANUAL.search(t):
        montos = [m / 12 for m in montos]
    if montos and _OTRA_MONEDA.search(t):
        return Veredicto(True, None, "Indica el monto en otra moneda")
    if montos:
        bajo, alto = min(montos), max(montos)
        if alto <= maximo:
            cumple: bool | None = True
        elif bajo > maximo:
            cumple = False
        else:
            cumple = None
        if cumple is not None and _DUDA.search(t):
            cumple = None
        texto = {True: "dentro", False: "por encima", None: "cruzando el límite"}[cumple]
        return Veredicto(True, cumple, f"Expectativa {texto} del rango ({minimo:g}–{maximo:g})")
    if _NEGOCIABLE.search(t) or _DUDA.search(t):
        return Veredicto(True, None, "No indica un monto concreto")
    return Veredicto(False, None, "La respuesta no indica un monto")


_REGLAS = {"minimo": _minimo, "maximo": _maximo, "si_no": _si_no, "nivel": _nivel, "rango": _rango}


def evaluar(respuesta: str, regla: dict[str, Any] | None) -> Veredicto:
    """Applies the rule to the answer. No rule means no objective evaluation → uncertain."""
    t = normalizar(respuesta)
    if not regla or regla.get("tipo") not in _REGLAS:
        return Veredicto(bool(t.strip()), None, "La pregunta no tiene una regla automática")
    return _REGLAS[regla["tipo"]](t, regla)
