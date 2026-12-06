// Flask API client. In development it goes through the Vite proxy (/api → :5000, without the prefix).

import type {
  Conversacion,
  DetalleCandidato,
  EntrevistaAgendada,
  FilaCandidato,
  RespuestaAgente,
  Resumen,
  Vacante,
  VacanteCompleta,
  VacanteEntrada,
} from './tipos'

const BASE = '/api'

async function pedir<T>(ruta: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${BASE}${ruta}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!r.ok) {
    const cuerpo = await r.json().catch(() => ({}))
    // Validation errors (422): {"error": "Entrada inválida", "detalle": [{msg, loc}, …]}
    const detalle = Array.isArray(cuerpo.detalle)
      ? cuerpo.detalle.map((d: { msg: string }) => d.msg.replace(/^Value error, /, '')).join(' · ')
      : ''
    throw new Error([cuerpo.error ?? `Error ${r.status}`, detalle].filter(Boolean).join(': '))
  }
  return (r.status === 204 ? undefined : await r.json()) as T
}

const json = (cuerpo: unknown, method = 'POST'): RequestInit => ({
  method,
  body: JSON.stringify(cuerpo),
})

export const api = {
  salud: () => pedir<{ status: string; modelo: string }>('/salud'),

  // Candidate
  vacantes: () => pedir<Vacante[]>('/vacantes'),
  postular: (vacante_id: number, nombre?: string, contacto?: string, sueldo_deseado?: number | null) =>
    pedir<{ candidato_id: number; conversacion_id: number }>(
      '/candidatos',
      json({ vacante_id, nombre: nombre || null, contacto: contacto || null, sueldo_deseado: sueldo_deseado ?? null }),
    ),
  conversacion: (id: number) => pedir<Conversacion>(`/conversaciones/${id}`),
  enviar: (id: number, texto: string) =>
    pedir<RespuestaAgente>(`/conversaciones/${id}/mensajes`, json({ texto })),

  // Recruiter panel
  resumen: () => pedir<Resumen>('/panel/resumen'),
  candidatos: (estado?: string) =>
    pedir<FilaCandidato[]>(`/panel/candidatos${estado ? `?estado=${estado}` : ''}`),
  candidato: (id: number) => pedir<DetalleCandidato>(`/panel/candidatos/${id}`),
  decidir: (id: number, resultado: 'avanza' | 'descarta', motivo: string) =>
    pedir<{ id: number; estado: string }>(
      `/panel/candidatos/${id}/decision`,
      json({ resultado, motivo }),
    ),
  eliminar: (id: number) => pedir<void>(`/panel/candidatos/${id}`, { method: 'DELETE' }),
  entrevistas: () => pedir<EntrevistaAgendada[]>('/panel/entrevistas'),

  // Openings (CRUD)
  vacantesPanel: () => pedir<VacanteCompleta[]>('/panel/vacantes'),
  vacante: (id: number) => pedir<VacanteCompleta>(`/panel/vacantes/${id}`),
  crearVacante: (datos: VacanteEntrada) => pedir<VacanteCompleta>('/panel/vacantes', json(datos)),
  editarVacante: (id: number, datos: VacanteEntrada) =>
    pedir<VacanteCompleta>(`/panel/vacantes/${id}`, json(datos, 'PUT')),
  activarVacante: (id: number, activa: boolean) =>
    pedir<VacanteCompleta>(`/panel/vacantes/${id}`, json({ activa }, 'PATCH')),
  eliminarVacante: (id: number) => pedir<void>(`/panel/vacantes/${id}`, { method: 'DELETE' }),
}
