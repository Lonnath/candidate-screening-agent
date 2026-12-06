// Describes in one sentence what the agent did with each tool (for the candidate detail),
// instead of showing the arguments and result as a raw object.
// It is in Spanish, like everything else coming from the agent (see i18n/textos.ts).

import { fechaHora } from './formato'

type Datos = Record<string, unknown>

const PROPUESTAS: Record<string, string> = { avanza: 'que avance', descarta: 'descartarlo', escala: 'pasarlo a una persona' }
const RESULTADOS: Record<string, string> = { avanza: 'avanza', descarta: 'queda descartado', escala: 'pasa a una persona' }

const texto = (v: unknown) => (v == null ? '' : String(v))
const recortar = (t: string, n = 120) => (t.length > n ? `${t.slice(0, n - 1)}…` : t)

export function describirHerramienta(
  nombre: string,
  argumentos: Datos,
  resultado: Datos,
  preguntas: Map<number, string>,
): string {
  const a = argumentos ?? {}
  const r = resultado ?? {}
  if (r.error) {
    return `El agente intentó usar «${nombre.replace(/_/g, ' ')}», pero no se pudo: ${recortar(texto(r.error))}.`
  }
  switch (nombre) {
    case 'consultar_requisitos':
      return 'El agente repasó los requisitos y las preguntas de la vacante.'
    case 'registrar_respuesta': {
      const pregunta = preguntas.get(Number(a.pregunta_id)) ?? `la pregunta ${texto(a.pregunta_id)}`
      const veredicto = a.cumple === true ? 'cumple' : a.cumple === false ? 'no cumple' : 'queda en duda'
      const pendientes = Array.isArray(r.preguntas_pendientes) ? r.preguntas_pendientes.length : null
      return (
        `El agente registró la respuesta a «${recortar(pregunta, 90)}»: «${recortar(texto(a.texto), 90)}». ` +
        `Según su lectura, ${veredicto}${a.justificacion ? ` (${recortar(texto(a.justificacion), 100)})` : ''}.` +
        (pendientes != null ? ` ${pendientes === 0 ? 'Ya no quedan preguntas.' : `Quedan ${pendientes} por hacer.`}` : '')
      )
    }
    case 'cambiar_estado': {
      const propuesta = PROPUESTAS[texto(a.propuesta)] ?? texto(a.propuesta)
      const final = RESULTADOS[texto(r.resultado)] ?? texto(r.resultado)
      return r.coincide_con_propuesta
        ? `El agente propuso ${propuesta} y las reglas del sistema lo confirmaron: el candidato ${final}.`
        : `El agente propuso ${propuesta}, pero las reglas del sistema decidieron otra cosa: el candidato ${final}.`
    }
    case 'escalar_humano':
      return `El agente pasó el caso a una persona del equipo. Motivo: ${recortar(texto(a.motivo))}.`
    case 'consultar_horarios': {
      const n = Array.isArray(r.horarios) ? r.horarios.length : 0
      return `El agente consultó la agenda y ofreció ${n} ${n === 1 ? 'horario' : 'horarios'} de entrevista${r.duracion_min ? ` de ${texto(r.duracion_min)} minutos` : ''}.`
    }
    case 'agendar_entrevista':
      // The time is shown in the opening's time zone (the same one the candidate saw)
      return `El agente agendó la entrevista para el ${fechaHora(texto(r.inicio || a.inicio), r.zona_horaria ? texto(r.zona_horaria) : undefined)}${r.zona_horaria ? ` (${texto(r.zona_horaria)})` : ''}.`
    default: {
      // New tool without its own sentence: its simple data, without the raw object
      const partes = Object.entries(a)
        .filter(([, v]) => v != null && typeof v !== 'object')
        .map(([k, v]) => `${k.replace(/_/g, ' ')}: ${texto(v)}`)
      return `El agente usó «${nombre.replace(/_/g, ' ')}»${partes.length ? ` (${partes.join(', ')})` : ''}.`
    }
  }
}
