// The candidate's ongoing conversation is remembered in this browser so it can be resumed.
// It is only a convenience: if storage is unavailable, it starts over.

const CLAVE = 'preseleccion.conversacion'

export function leerConversacion(): number | null {
  try {
    const valor = Number(localStorage.getItem(CLAVE))
    return Number.isInteger(valor) && valor > 0 ? valor : null
  } catch {
    return null
  }
}

export function recordarConversacion(id: number | null) {
  try {
    if (id === null) localStorage.removeItem(CLAVE)
    else localStorage.setItem(CLAVE, String(id))
  } catch {
    /* no storage: nothing happens */
  }
}
