// Readable texts for an opening: question rules, interview schedule and currencies.
// Everything comes out in the UI language (see i18n/idioma.ts).

import type { Agenda, Nivel, Regla } from '../api/tipos'
import { idiomaActual, t } from '../i18n/idioma'

// Monday = 0, as in the API. 2024-01-01 was a Monday: the names come from Intl based on that.
const nombreDia = (i: number, weekday: 'long' | 'short') =>
  new Intl.DateTimeFormat(idiomaActual(), { weekday, timeZone: 'UTC' }).format(Date.UTC(2024, 0, 1 + i))
const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

/** "lunes"… / "Monday"… */
export const dias = () => [0, 1, 2, 3, 4, 5, 6].map((i) => nombreDia(i, 'long'))
/** "Lun"… / "Mon"… */
export const diasCortos = () => [0, 1, 2, 3, 4, 5, 6].map((i) => capital(nombreDia(i, 'short').replace('.', '')))

export const TIPOS_REGLA: Regla['tipo'][] = ['minimo', 'maximo', 'si_no', 'nivel', 'rango']
export const nombreRegla = (tipo: Regla['tipo']) => t(`regla.${tipo}`)
export const nombreNivel = (n: Nivel) => t(`nivel.${n}`)

const unidad = (u: string, n: number) =>
  u === 'anios' ? t(n === 1 ? 'unidad.anio' : 'unidad.anios') : t(n === 1 ? 'unidad.dia' : 'unidad.dias')

/** How the local model evaluates the answer, in one sentence. */
export function describirRegla(regla: Regla | null): string {
  if (!regla) return t('regla.sin')
  switch (regla.tipo) {
    case 'minimo':
      return t('regla.dMinimo', { valor: regla.valor, unidad: unidad(regla.unidad, regla.valor) })
    case 'maximo':
      return t('regla.dMaximo', { valor: regla.valor, unidad: unidad(regla.unidad, regla.valor) })
    case 'si_no':
      return t('regla.dSiNo', {
        esperado: t(regla.esperado ? 'regla.si' : 'regla.no'),
        extra: regla.palabras?.length ? t('regla.tambien', { palabras: regla.palabras.join(', ') }) : '',
      })
    case 'nivel':
      return t('regla.dNivel', { nivel: nombreNivel(regla.minimo) })
    case 'rango':
      return t('regla.dRango', { min: regla.min, max: regla.max })
  }
}

/** "lun, mar, mié · 10:00–13:00 y 15:00–17:00" */
export function describirAgenda(agenda: Agenda): string {
  const cortos = diasCortos()
  const lista = agenda.dias.map((d) => cortos[d].toLowerCase()).join(', ')
  const franjas = agenda.franjas.map(([a, b]) => `${a}–${b}`).join(` ${t('comun.y')} `)
  return `${lista} · ${franjas}`
}

// --- Currencies ----------------------------------------------------------------------------
// ISO 4217 codes and their names come from the browser (Intl): no list to maintain.

export interface OpcionMoneda {
  codigo: string
  nombre: string
}

/** The most used in the region (listed first in the picker). The Colombian peso heads the
 *  list by priority, but the default for a new opening is still USD. */
const FRECUENTES = [
  'COP', 'USD', 'EUR', 'MXN', 'PEN', 'CLP', 'ARS', 'BRL', 'UYU', 'BOB', 'PYG', 'GTQ', 'CRC',
  'DOP', 'HNL', 'NIO', 'PAB', 'VES', 'CAD', 'GBP',
]

// Computed once per language (there are 162 currencies).
const cache = new Map<string, { frecuentes: OpcionMoneda[]; todas: OpcionMoneda[] }>()

/** Frequent currencies and all of them (sorted by name), with names in the current language. */
export function monedas() {
  const idioma = idiomaActual()
  let r = cache.get(idioma)
  if (!r) {
    const nombres = new Intl.DisplayNames([idioma], { type: 'currency' })
    const opcion = (codigo: string): OpcionMoneda => ({ codigo, nombre: nombres.of(codigo) ?? codigo })
    r = {
      frecuentes: FRECUENTES.map(opcion),
      todas: Intl.supportedValuesOf('currency')
        .map(opcion)
        .sort((a, b) => a.nombre.localeCompare(b.nombre, idioma)),
    }
    cache.set(idioma, r)
  }
  return r
}
