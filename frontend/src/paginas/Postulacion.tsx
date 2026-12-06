// Candidate start page: sees the opening, optionally leaves their name and contact and starts the chat.

import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { api } from '../api/cliente'
import type { Vacante } from '../api/tipos'
import { t, useIdioma } from '../i18n/idioma'
import { rangoSueldo } from '../util/formato'
import { leerConversacion, recordarConversacion } from '../util/sesion'

/** "Modalidad: remoto…" → ["Modalidad", "remoto…"] to show the description as a list. */
function filas(descripcion: string): [string, string][] {
  return descripcion
    .split('\n')
    .filter(Boolean)
    .map((linea) => {
      const i = linea.indexOf(':')
      return i > 0 ? [linea.slice(0, i), linea.slice(i + 1).trim()] : ['', linea]
    })
}

function TarjetaVacante({ vacante }: { vacante: Vacante }) {
  const navegar = useNavigate()
  const [nombre, setNombre] = useState('')
  const [contacto, setContacto] = useState('')
  const [sueldo, setSueldo] = useState('') // digits only
  const rango = rangoSueldo(vacante.sueldo_min, vacante.sueldo_max, vacante.moneda)
  const postular = useMutation({
    mutationFn: () =>
      api.postular(vacante.id, nombre.trim(), contacto.trim(), sueldo ? Number(sueldo) : null),
    onSuccess: ({ conversacion_id }) => {
      recordarConversacion(conversacion_id)
      navegar(`/c/${conversacion_id}`)
    },
  })

  function enviar(e: FormEvent) {
    e.preventDefault()
    postular.mutate()
  }

  return (
    <section className="tarjeta vacante">
      <h2>{vacante.titulo}</h2>
      <dl>
        {filas(vacante.descripcion).map(([clave, valor]) => (
          <div key={clave + valor} style={{ display: 'contents' }}>
            <dt>{clave}</dt>
            <dd>{valor}</dd>
          </div>
        ))}
        {rango && (
          <div style={{ display: 'contents' }}>
            <dt>{t('post.sueldo')}</dt>
            <dd>{rango}</dd>
          </div>
        )}
      </dl>
      <p className="tenue">
        {t('post.resumen', { n: vacante.preguntas, min: vacante.duracion_entrevista_min })}
      </p>
      <form className="formulario" onSubmit={enviar}>
        <label>
          {t('post.nombre')}
          <input className="campo" value={nombre} onChange={(e) => setNombre(e.target.value)} maxLength={200} />
        </label>
        <label>
          {t('post.contacto')}
          <input className="campo" value={contacto} onChange={(e) => setContacto(e.target.value)} maxLength={200} />
        </label>
        <label>
          {t('post.sueldoDeseado', { moneda: vacante.moneda })}
          <input
            className="campo"
            inputMode="numeric"
            placeholder={vacante.sueldo_min ? String(vacante.sueldo_min) : t('post.ejemploSueldo')}
            value={sueldo}
            onChange={(e) => setSueldo(e.target.value.replace(/\D/g, '').slice(0, 8))}
          />
        </label>
        <div className="acciones">
          <button className="boton primario" disabled={postular.isPending}>
            {postular.isPending ? t('post.creando') : t('post.postularme')}
          </button>
          {postular.isError && <span className="error">{postular.error.message}</span>}
        </div>
      </form>
    </section>
  )
}

export default function Postulacion() {
  useIdioma()
  const vacantes = useQuery({ queryKey: ['vacantes'], queryFn: api.vacantes })
  const previa = leerConversacion()

  return (
    <div className="bienvenida">
      <h1>{t('post.titulo')}</h1>
      <p className="tenue">{t('post.intro')}</p>
      {previa && (
        <div className="aviso continuar">
          <span>{t('post.enCurso')}</span>
          <Link className="boton" to={`/c/${previa}`}>
            {t('post.continuar')}
          </Link>
        </div>
      )}
      {vacantes.isPending && <p className="tenue">{t('post.cargando')}</p>}
      {vacantes.isError && <p className="error">{t('post.errorCarga', { error: vacantes.error.message })}</p>}
      {vacantes.data?.length === 0 && (
        <p className="vacio">
          {t('post.sinVacantes')} ({t('post.enDesarrollo')} <code>uv run flask --app preseleccion sembrar</code>)
        </p>
      )}
      {vacantes.data?.map((v) => <TarjetaVacante key={v.id} vacante={v} />)}
    </div>
  )
}
