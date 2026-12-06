// Types of the Flask API responses (src/preseleccion/api/routes.py and api/panel.py).

export type Estado = 'en_conversacion' | 'avanza' | 'descartado' | 'escalado'

export interface Vacante {
  id: number
  titulo: string
  descripcion: string
  preguntas: number
  duracion_entrevista_min: number
  sueldo_min: number | null // monthly; null = not published
  sueldo_max: number | null
  moneda: string // ISO 4217: USD, MXN, COP…
}

export interface Opcion {
  texto: string // what the candidate sees: "martes 01/12 a las 10:00"
  valor: string // what is sent to the agent: "Opción 1"
}

export interface MensajeVisible {
  rol: 'candidato' | 'agente'
  texto: string
}

export interface Conversacion {
  conversacion_id: number
  vacante: string
  nombre: string | null
  mensajes: MensajeVisible[]
  opciones: Opcion[]
  cerrada: boolean
}

export interface RespuestaAgente {
  respuesta: string
  opciones: Opcion[]
  cerrada: boolean
}

// --- Recruiter panel ---------------------------------------------------------------------

export interface Entrevista {
  inicio: string
  fin: string
  entrevistador: string
}

export interface Resumen {
  total: number
  por_estado: Record<Estado, number>
  entrevistas_proximas: number
}

/** Candidate's desired salary compared with their opening's range (api/panel.py). */
export interface Sueldo {
  deseado: number
  moneda: string
  min: number | null
  max: number | null
  comparacion: 'dentro' | 'por_encima' | 'por_debajo' | null // null: the opening does not publish a salary
}

export interface FilaCandidato {
  id: number
  nombre: string | null
  contacto: string | null
  vacante: string
  estado: Estado
  creado_en: string
  respondidas: number
  preguntas: number
  ultima_decision: { resultado: string; origen: string } | null
  entrevista: Entrevista | null
  sueldo: Sueldo | null
}

export interface RespuestaEvaluada {
  pregunta_id: number
  pregunta: string
  criterio: string
  eliminatoria: boolean
  respuesta: string | null
  cumple: boolean | null
  respondida: boolean
  justificacion: string | null
}

export interface DecisionRegistrada {
  resultado: string
  motivos: string[]
  origen: 'reglas' | 'agente' | 'humano'
  creada_en: string
}

export type Evento =
  | { tipo: 'mensaje'; rol: 'candidato' | 'agente'; texto: string }
  | { tipo: 'herramienta'; nombre: string; argumentos: Record<string, unknown>; resultado: Record<string, unknown> }

export interface DetalleCandidato {
  id: number
  nombre: string | null
  contacto: string | null
  estado: Estado
  creado_en: string
  vacante: { id: number; titulo: string }
  sueldo: Sueldo | null
  respuestas: RespuestaEvaluada[]
  decisiones: DecisionRegistrada[]
  entrevista: Entrevista | null
  conversacion: Evento[]
}

export interface EntrevistaAgendada extends Entrevista {
  candidato_id: number
  nombre: string | null
  contacto: string | null
  vacante: string
  zona_horaria: string
}

// --- Openings (panel CRUD, api/vacantes.py) ---------------------------------------------------

export type Nivel = 'basico' | 'intermedio' | 'avanzado'
export type Unidad = 'anios' | 'dias'

/** Verifiable rule for a question (applied by the local model, see dominio/evaluacion.py). */
export type Regla =
  | { tipo: 'minimo'; valor: number; unidad: Unidad; palabras?: string[] }
  | { tipo: 'maximo'; valor: number; unidad: Unidad }
  | { tipo: 'si_no'; esperado: boolean; palabras?: string[] }
  | { tipo: 'nivel'; minimo: Nivel }
  | { tipo: 'rango'; min: number; max: number }

export interface PreguntaVacante {
  id: number
  orden: number
  texto: string
  criterio: string
  regla: Regla | null
  eliminatoria: boolean
}

export interface Agenda {
  dias: number[] // 0 = Monday … 6 = Sunday
  franjas: [string, string][] // ["10:00", "13:00"]
}

export interface VacanteCompleta {
  id: number
  titulo: string
  descripcion: string
  activa: boolean
  entrevistador: string
  zona_horaria: string
  duracion_entrevista_min: number
  agenda: Agenda
  sueldo_min: number | null
  sueldo_max: number | null
  moneda: string
  postulaciones: number
  preguntas: PreguntaVacante[]
}

/** What POST and PUT accept: questions without `id` are new; order follows the list. */
export type VacanteEntrada = Omit<VacanteCompleta, 'id' | 'postulaciones' | 'preguntas'> & {
  preguntas: (Omit<PreguntaVacante, 'id' | 'orden'> & { id?: number })[]
}
