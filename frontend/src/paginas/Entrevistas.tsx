// Scheduled interviews, grouped by day in the opening's time zone.

import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/cliente'
import type { EntrevistaAgendada } from '../api/tipos'
import { t, useIdioma } from '../i18n/idioma'
import { dia, hora } from '../util/formato'

export default function Entrevistas() {
  useIdioma()
  const consulta = useQuery({ queryKey: ['entrevistas'], queryFn: api.entrevistas })
  const [ahora] = useState(() => Date.now()) // moment the page was opened

  if (consulta.isPending) return <p className="tenue">{t('comun.cargando')}</p>
  if (consulta.isError) return <p className="error">{consulta.error.message}</p>

  const proximas = consulta.data.filter((e) => new Date(e.fin).getTime() >= ahora)
  const grupos = new Map<string, EntrevistaAgendada[]>()
  for (const e of proximas) {
    const clave = dia(e.inicio, e.zona_horaria)
    grupos.set(clave, [...(grupos.get(clave) ?? []), e])
  }

  return (
    <div className="pagina">
      <h1>{t('ent.titulo')}</h1>
      <p className="tenue">{t('ent.intro')}</p>
      {proximas.length === 0 && <p className="vacio">{t('ent.sinProximas')}</p>}
      {[...grupos].map(([fecha, lista]) => (
        <section key={fecha} className="dia">
          <h2>{fecha}</h2>
          <div className="lista-entrevistas">
            {lista.map((e) => (
              <Link key={e.candidato_id} to={`/panel/${e.candidato_id}`} className="tarjeta">
                <span className="hora">
                  {hora(e.inicio, e.zona_horaria)} – {hora(e.fin, e.zona_horaria)}
                </span>
                <strong>{e.nombre || t('comun.candidatoN', { id: e.candidato_id })}</strong>
                <span className="tenue">
                  {e.vacante} · {e.entrevistador}
                </span>
                <span className="tenue">{e.zona_horaria}</span>
              </Link>
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}
