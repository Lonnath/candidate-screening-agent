// Candidate's desired salary compared against the opening's range.
// Fixed status colors: within = ok, above = warning, below = neutral.

import type { Sueldo } from '../api/tipos'
import { t } from '../i18n/idioma'
import { dinero, nombreComparacion, rangoSueldo } from '../util/formato'

export function SueldoDeseado({ s, detalle = false }: { s: Sueldo | null; detalle?: boolean }) {
  if (!s) return <span className="tenue">—</span>
  const rango = rangoSueldo(s.min, s.max, s.moneda)
  return (
    <span className="sueldo">
      <strong>{dinero(s.deseado, s.moneda)}</strong>
      {s.comparacion ? (
        <span className={`comparacion ${s.comparacion}`}>{nombreComparacion(s.comparacion)}</span>
      ) : (
        <span className="tenue">{t('sueldo.noPublica')}</span>
      )}
      {detalle && rango && <span className="tenue">{t('sueldo.deLaVacante', { rango })}</span>}
    </span>
  )
}
