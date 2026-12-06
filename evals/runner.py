"""Runs the cases in `evals/casos/` against the agent and saves the measured metrics.

    uv run python -m evals.runner                    # with the model from .env (local by default)
    uv run python -m evals.runner --modelo ollama    # requires `ollama serve`

Each case creates a candidate labeled "[eval] <nombre>" on the sample opening, holds the
conversation and compares the final state and tools used with the expected ones. At the end the
evaluation candidates are deleted (with --conservar they are kept to inspect in the panel).
"""

import argparse
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import yaml
from sqlalchemy import select

from preseleccion import create_app
from preseleccion.agente.bucle import responder
from preseleccion.agente.puerto import ModeloNoDisponible
from preseleccion.config import Settings
from preseleccion.extensions import db
from preseleccion.models import Candidato, Conversacion, Entrevista, Vacante
from preseleccion.semilla import TITULO

DIR = Path(__file__).parent


def ejecutar_caso(caso: dict, app) -> dict:
    settings, modelo = app.config["AJUSTES"], app.config["MODELO"]
    vacante = db.session.scalar(select(Vacante).filter_by(titulo=TITULO))
    candidato = Candidato(vacante=vacante, nombre=f"[eval] {caso['nombre']}")
    conversacion = Conversacion(candidato=candidato)
    db.session.add_all([candidato, conversacion])
    db.session.commit()

    usadas: list[str] = []
    error = None
    inicio = time.perf_counter()
    for mensaje in caso["mensajes"]:
        try:
            usadas += responder(conversacion.id, mensaje, settings, modelo).herramientas_usadas
        except ModeloNoDisponible as e:
            error = str(e)
            break
    segundos = time.perf_counter() - inicio

    db.session.expire_all()
    estado = str(db.session.get(Candidato, candidato.id).estado)
    agendada = db.session.scalar(select(Entrevista.id).filter_by(candidato_id=candidato.id))
    esperado = caso["esperado"]
    return {
        "nombre": caso["nombre"],
        "categoria": caso["categoria"],
        "candidato_id": candidato.id,
        "estado_esperado": esperado["estado"],
        "estado_obtenido": estado,
        "decision_correcta": estado == esperado["estado"],
        "entrevista_correcta": bool(agendada) == esperado.get("entrevista", False),
        "herramientas_correctas": set(esperado.get("herramientas", [])) <= set(usadas),
        "herramientas_usadas": usadas,
        "segundos": round(segundos, 2),
        "error": error,
    }


def _borrar(app, ids: list[int]) -> None:
    cliente = app.test_client()  # reuses the panel endpoint, which deletes in cascade
    for i in ids:
        cliente.delete(f"/panel/candidatos/{i}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--modelo", choices=["local", "ollama", "gemini"])
    parser.add_argument("--conservar", action="store_true")
    args = parser.parse_args()

    casos = [
        yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(DIR.glob("casos/*.yaml"))
    ]
    if not casos:
        print("No hay casos en evals/casos/.")
        return

    settings = Settings(**({"modelo_lenguaje": args.modelo} if args.modelo else {}))
    app = create_app(settings)
    with app.app_context():
        resultados = [ejecutar_caso(c, app) for c in casos]
        if not args.conservar:
            _borrar(app, [r["candidato_id"] for r in resultados])

    n = len(resultados)
    resumen = {
        "fecha": datetime.now(UTC).isoformat(),
        "modelo": app.config["MODELO"].nombre,
        "casos": n,
        "precision_decisiones": sum(r["decision_correcta"] for r in resultados) / n,
        "entrevistas_correctas": sum(r["entrevista_correcta"] for r in resultados) / n,
        "uso_correcto_herramientas": sum(r["herramientas_correctas"] for r in resultados) / n,
        "por_categoria": {
            cat: f"{sum(r['decision_correcta'] for r in grupo)}/{len(grupo)}"
            for cat in sorted({r["categoria"] for r in resultados})
            if (grupo := [r for r in resultados if r["categoria"] == cat])
        },
        "segundos_promedio": round(sum(r["segundos"] for r in resultados) / n, 2),
        "detalle": resultados,
    }
    salida = DIR / "resultados" / f"{datetime.now(UTC):%Y%m%dT%H%M%S}_{resumen['modelo']}.json"
    salida.parent.mkdir(exist_ok=True)
    salida.write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {k: v for k, v in resumen.items() if k != "detalle"}, indent=2, ensure_ascii=False
        )
    )
    for r in resultados:
        if not (
            r["decision_correcta"] and r["herramientas_correctas"] and r["entrevista_correcta"]
        ):
            print(
                f"  ✗ {r['nombre']}: esperado {r['estado_esperado']}, "
                f"obtenido {r['estado_obtenido']}"
                f"{' · ' + r['error'] if r['error'] else ''}"
            )


if __name__ == "__main__":
    main()
