// UI language: Spanish or English.
//
// A minimal "store": the current language, a list of listeners and
// useSyncExternalStore so React re-renders when it changes. Saved in this browser;
// the first time the browser's language is used (English if it starts with "en", otherwise Spanish).
//
// `t()` translates a key and fills in its variables: t('vac.eliminatorias', { n: 3 }).
// Dates, amounts, days and currencies use `idiomaActual()` (see util/formato.ts and util/vacantes.ts).

import { useSyncExternalStore } from 'react'
import { en, es, type Clave } from './textos'

export type Idioma = 'es' | 'en'
export const IDIOMAS: Idioma[] = ['es', 'en']

const CLAVE = 'preseleccion.idioma'

function inicial(): Idioma {
  try {
    const guardado = localStorage.getItem(CLAVE)
    if (guardado === 'es' || guardado === 'en') return guardado
  } catch {
    /* no storage */
  }
  return navigator.language?.toLowerCase().startsWith('en') ? 'en' : 'es'
}

let actual: Idioma = inicial()
const oyentes = new Set<() => void>()

function aplicar() {
  document.documentElement.lang = actual
  document.title = t('app.titulo')
}

export function idiomaActual(): Idioma {
  return actual
}

export function cambiarIdioma(idioma: Idioma) {
  if (idioma === actual) return
  actual = idioma
  aplicar()
  try {
    localStorage.setItem(CLAVE, idioma)
  } catch {
    /* no storage: only applies to this tab */
  }
  oyentes.forEach((avisar) => avisar())
}

export function t(clave: Clave, variables?: Record<string, string | number>): string {
  let texto: string = (actual === 'en' ? en : es)[clave]
  for (const [nombre, valor] of Object.entries(variables ?? {})) {
    texto = texto.replaceAll(`{${nombre}}`, String(valor))
  }
  return texto
}

aplicar()

function suscribir(avisar: () => void) {
  oyentes.add(avisar)
  return () => oyentes.delete(avisar)
}

/** The current language; the component using it re-renders when it changes. */
export function useIdioma(): Idioma {
  return useSyncExternalStore(suscribir, idiomaActual)
}
