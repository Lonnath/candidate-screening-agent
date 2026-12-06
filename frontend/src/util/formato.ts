// Formatting of dates, states and amounts according to the UI language (see i18n/idioma.ts).

import type { Estado } from '../api/tipos'
import { idiomaActual, t } from '../i18n/idioma'

// Dates: 'es' (24 h). Amounts: 'es-419' (thousands separator also for 4 digits).
const LOCALE = { es: 'es', en: 'en-US' } as const
const LOCALE_NUMEROS = { es: 'es-419', en: 'en-US' } as const
const locale = () => LOCALE[idiomaActual()]

export const nombreEstado = (e: Estado) => t(`estado.${e}`)

export function nombreOrigen(origen: string): string {
  return origen === 'reglas' || origen === 'agente' || origen === 'humano' ? t(`origen.${origen}`) : origen
}

export function nombreResultado(resultado: string): string {
  return resultado === 'avanza' || resultado === 'descarta' || resultado === 'escala'
    ? t(`resultado.${resultado}`)
    : resultado
}

/** Date and time in the given zone (the browser's by default). */
export function fechaHora(iso: string, zona?: string): string {
  return new Intl.DateTimeFormat(locale(), {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: zona,
  }).format(new Date(iso))
}

export function dia(iso: string, zona?: string): string {
  return new Intl.DateTimeFormat(locale(), {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    timeZone: zona,
  }).format(new Date(iso))
}

export function hora(iso: string, zona?: string): string {
  return new Intl.DateTimeFormat(locale(), { timeStyle: 'short', timeZone: zona }).format(new Date(iso))
}

// --- Salaries ------------------------------------------------------------------------------

const monto = (n: number) => new Intl.NumberFormat(LOCALE_NUMEROS[idiomaActual()], { maximumFractionDigits: 0 }).format(n)

/** "USD 1,500": currency code and whole amount with thousands separator. */
export function dinero(cantidad: number, moneda: string): string {
  return `${moneda} ${monto(cantidad)}`
}

/** Monthly range of an opening, or null if it does not publish a salary. */
export function rangoSueldo(min: number | null, max: number | null, moneda: string): string | null {
  if (min !== null && max !== null) return t('sueldo.rango', { min: dinero(min, moneda), max: monto(max) })
  if (min !== null) return t('sueldo.desde', { min: dinero(min, moneda) })
  if (max !== null) return t('sueldo.hasta', { max: dinero(max, moneda) })
  return null
}

export const nombreComparacion = (c: 'dentro' | 'por_encima' | 'por_debajo') => t(`sueldo.${c}`)
