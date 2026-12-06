// Recruiter panel: summary by state and filterable candidate list.

import { useQuery } from '@tanstack/react-query'
import { useNavigate, useSearchParams } from 'react-router'
import { api } from '../api/cliente'
import type { Estado } from '../api/tipos'
import { SueldoDeseado } from '../componentes/SueldoDeseado'
import { t, useIdioma } from '../i18n/idioma'
import { fechaHora, nombreEstado, nombreOrigen, nombreResultado } from '../util/formato'

const FILTROS: (Estado | '')[] = ['', 'escalado', 'avanza', 'en_conversacion', 'descartado']

export default function Panel() {
  useIdioma()
  const [params, setParams] = useSearchParams()
  const estado = params.get('estado') ?? ''
  const navegar = useNavigate()
  const resumen = useQuery({ queryKey: ['resumen'], queryFn: api.resumen })
  const candidatos = useQuery({
    queryKey: ['candidatos', estado],
    queryFn: () => api.candidatos(estado || undefined),
  })

  const r = resumen.data
  return (
    <div className="pagina">
      <h1>{t('panel.titulo')}</h1>
      {r && (
        <div className="resumen">
          <div className="tarjeta">
            <div className="valor">{r.total}</div>
            <div className="etiqueta">{t('panel.postulaciones')}</div>
          </div>
          {(['escalado', 'avanza', 'en_conversacion', 'descartado'] as Estado[]).map((e) => (
            <div className="tarjeta" key={e}>
              <div className="valor">{r.por_estado[e]}</div>
              <div className="etiqueta">{nombreEstado(e)}</div>
            </div>
          ))}
          <div className="tarjeta">
            <div className="valor">{r.entrevistas_proximas}</div>
            <div className="etiqueta">{t('panel.entrevistasProximas')}</div>
          </div>
        </div>
      )}

      <div className="fila-controles" role="group" aria-label={t('panel.filtrar')}>
        {FILTROS.map((f) => (
          <button
            key={f || 'todos'}
            className={`chip ${estado === f ? 'activo' : ''}`}
            aria-pressed={estado === f}
            onClick={() => setParams(f ? { estado: f } : {})}
          >
            {f ? nombreEstado(f) : t('panel.todos')}
          </button>
        ))}
        {estado === 'escalado' && <span className="tenue">{t('panel.notaEscalados')}</span>}
      </div>

      {candidatos.isError && <p className="error">{candidatos.error.message}</p>}
      {candidatos.data?.length === 0 && <p className="vacio">{t('panel.sinCandidatos')}</p>}
      {!!candidatos.data?.length && (
        <div className="tabla-envoltura">
          <table className="tabla">
            <thead>
              <tr>
                <th>{t('col.candidato')}</th>
                <th>{t('col.estado')}</th>
                <th>{t('col.preguntas')}</th>
                <th>{t('col.sueldo')}</th>
                <th>{t('col.ultimaDecision')}</th>
                <th>{t('col.entrevista')}</th>
                <th>{t('col.postulacion')}</th>
              </tr>
            </thead>
            <tbody>
              {candidatos.data.map((c) => (
                <tr
                  key={c.id}
                  className="clic"
                  tabIndex={0}
                  onClick={() => navegar(`/panel/${c.id}`)}
                  onKeyDown={(e) => e.key === 'Enter' && navegar(`/panel/${c.id}`)}
                >
                  <td>
                    <strong>{c.nombre || t('comun.candidatoN', { id: c.id })}</strong>
                    <div className="tenue">{c.contacto || c.vacante}</div>
                  </td>
                  <td>
                    <span className={`estado ${c.estado}`}>{nombreEstado(c.estado)}</span>
                  </td>
                  <td className="num">
                    {c.respondidas}/{c.preguntas}
                  </td>
                  <td>
                    <SueldoDeseado s={c.sueldo} />
                  </td>
                  <td>
                    {c.ultima_decision
                      ? `${nombreResultado(c.ultima_decision.resultado)} · ${nombreOrigen(c.ultima_decision.origen)}`
                      : '—'}
                  </td>
                  <td>{c.entrevista ? fechaHora(c.entrevista.inicio) : '—'}</td>
                  <td className="tenue">{fechaHora(c.creado_en)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
