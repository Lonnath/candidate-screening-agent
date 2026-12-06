"""Console commands.

- `flask --app preseleccion sembrar`: creates or updates the sample opening.
- `flask --app preseleccion chat`: chat with the agent from the terminal (creates a new
  candidate if `--conversacion` is not given).
"""

import click
from flask import current_app

from .agente.bucle import responder
from .agente.modelos import crear_modelo
from .extensions import db
from .models import Candidato, Conversacion, Vacante


@click.command("sembrar")
def sembrar() -> None:
    from .semilla import sembrar as crear

    vacante = crear()
    click.echo(f"Vacante {vacante.id}: {vacante.titulo} ({len(vacante.preguntas)} preguntas)")


@click.command("chat")
@click.option("--conversacion", "conversacion_id", type=int, default=None)
@click.option("--vacante", "vacante_id", type=int, default=None)
def chat(conversacion_id: int | None, vacante_id: int | None) -> None:
    settings = current_app.config["AJUSTES"]
    modelo = crear_modelo(settings)
    if conversacion_id is None:
        vacante = (
            db.session.get(Vacante, vacante_id)
            if vacante_id
            else db.session.query(Vacante).filter_by(activa=True).first()
        )
        if vacante is None:
            raise click.ClickException("No hay vacantes: ejecuta primero `flask sembrar`.")
        candidato = Candidato(vacante=vacante, nombre="Consola")
        conversacion = Conversacion(candidato=candidato)
        db.session.add_all([candidato, conversacion])
        db.session.commit()
        conversacion_id = conversacion.id
    click.echo(f"Conversación {conversacion_id} · modelo {modelo.nombre}. Ctrl+C para salir.")
    while True:
        texto = click.prompt("Tú", prompt_suffix=": ")
        r = responder(conversacion_id, texto, settings, modelo)
        click.echo(f"Agente: {r.texto}")
        if r.herramientas_usadas:
            click.echo(
                click.style(f"  [herramientas: {', '.join(r.herramientas_usadas)}]", dim=True)
            )
