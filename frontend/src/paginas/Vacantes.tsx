// Panel list of openings: create, edit, activate/deactivate and delete.
// An opening with applications is not deleted (it would lose its history): it is deactivated.

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/cliente'
import type { VacanteCompleta } from '../api/tipos'
import { t, useIdioma } from '../i18n/idioma'
import { rangoSueldo } from '../util/formato'
import { describirAgenda } from '../util/vacantes'

function TarjetaVacante({
  v,
  alError,
}: {
  v: VacanteCompleta
  alError: (mensaje: string | null) => void
}) {
  const cliente = useQueryClient()
  const refrescar = () => {
    alError(null)
    cliente.invalidateQueries({ queryKey: ['vacantes-panel'] })
    cliente.invalidateQueries({ queryKey: ['vacantes'] }) // the ones the candidate sees
  }
  const activar = useMutation({
    mutationFn: () => api.activarVacante(v.id, !v.activa),
    onSuccess: refrescar,
    onError: (e) => alError(e.message),
  })
  const eliminar = useMutation({
    mutationFn: () => api.eliminarVacante(v.id),
    onSuccess: refrescar,
    onError: (e) => alError(e.message),
  })
  const eliminatorias = v.preguntas.filter((p) => p.eliminatoria).length
  const resumen = v.descripcion.split('\n').find(Boolean) ?? ''

  return (
    <article className={`tarjeta tarjeta-vacante ${v.activa ? '' : 'inactiva'}`}>
      <header>
        <h2>
          <Link to={`/vacantes/${v.id}`}>{v.titulo}</Link>
        </h2>
        <span className={`estado ${v.activa ? 'avanza' : 'en_conversacion'}`}>
          {v.activa ? t('vac.recibe') : t('vac.inactiva')}
        </span>
      </header>
      <p className="tenue resumen-vacante">{resumen}</p>
      <dl className="datos-vacante">
        <div>
          <dt>{t('vac.preguntas')}</dt>
          <dd>
            {v.preguntas.length} <span className="tenue">{t('vac.eliminatorias', { n: eliminatorias })}</span>
          </dd>
        </div>
        <div>
          <dt>{t('vac.sueldo')}</dt>
          <dd>
            {rangoSueldo(v.sueldo_min, v.sueldo_max, v.moneda) ?? (
              <span className="tenue">{t('vac.noPublica')}</span>
            )}
          </dd>
        </div>
        <div>
          <dt>{t('vac.postulaciones')}</dt>
          <dd>{v.postulaciones}</dd>
        </div>
        <div>
          <dt>{t('vac.entrevista')}</dt>
          <dd>
            {t('vac.minutos', { n: v.duracion_entrevista_min })} · {describirAgenda(v.agenda)}
          </dd>
        </div>
      </dl>
      <div className="botones">
        <Link className="boton" to={`/vacantes/${v.id}`}>
          {t('comun.editar')}
        </Link>
        <button className="boton" disabled={activar.isPending} onClick={() => activar.mutate()}>
          {v.activa ? t('vac.desactivar') : t('vac.activar')}
        </button>
        <button
          className="boton peligro-suave"
          disabled={eliminar.isPending || v.postulaciones > 0}
          title={
            v.postulaciones > 0
              ? t('vac.conPostulaciones')
              : t('vac.eliminarTitulo')
          }
          onClick={() => {
            if (window.confirm(t('vac.confirmar', { titulo: v.titulo }))) {
              eliminar.mutate()
            }
          }}
        >
          {t('comun.eliminar')}
        </button>
      </div>
    </article>
  )
}

export default function Vacantes() {
  useIdioma()
  const consulta = useQuery({ queryKey: ['vacantes-panel'], queryFn: api.vacantesPanel })
  const [error, setError] = useState<string | null>(null)

  return (
    <div className="pagina">
      <div className="cabecera-detalle">
        <div>
          <h1>{t('vac.titulo')}</h1>
          <p className="tenue">{t('vac.intro')}</p>
        </div>
        <Link className="boton primario" to="/vacantes/nueva">
          {t('vac.nueva')}
        </Link>
      </div>

      {error && (
        <div className="aviso error" role="alert">
          <span>{error}</span>
          <button className="boton chico" onClick={() => setError(null)}>
            {t('comun.cerrar')}
          </button>
        </div>
      )}
      {consulta.isPending && <p className="tenue">{t('comun.cargando')}</p>}
      {consulta.isError && <p className="error">{consulta.error.message}</p>}
      {consulta.data?.length === 0 && (
        <p className="vacio">{t('vac.vacio')}</p>
      )}
      <div className="lista-vacantes">
        {consulta.data?.map((v) => <TarjetaVacante key={v.id} v={v} alError={setError} />)}
      </div>
    </div>
  )
}
