# Evaluations

Each case is a YAML file in `evals/casos/` with a simulated conversation between the candidate and
the sample opening (`semilla.py`):

```yaml
nombre: cumple_todo
categoria: cumple            # cumple | no_cumple | ambiguo | fuera_de_tema
mensajes:
  - "Hola, me interesa la vacante"
  - "..."
esperado:
  estado: avanza             # avanza | descartado | escalado | en_conversacion
  entrevista: true           # whether an interview must be booked (false by default)
  herramientas: [consultar_requisitos, registrar_respuesta, cambiar_estado]   # minimum set
```

Metrics: correct decisions (final state), correct interviews, correct tool usage (the expected
tools are among those used) and time per conversation. Results are saved to
`evals/resultados/<fecha>_<modelo>.json`.
