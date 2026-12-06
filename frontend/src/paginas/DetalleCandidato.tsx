// Candidate detail: evaluated answers, decisions (rules, agent or person),
// interview, full conversation with the tools used and the manual decision.

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { api } from '../api/cliente'
import type { DetalleCandidato as Detalle, RespuestaEvaluada } from '../api/tipos'
import { SueldoDeseado } from '../componentes/SueldoDeseado'
import { t, useIdioma } from '../i18n/idioma'
import { fechaHora, nombreEstado, nombreOrigen, nombreResultado } from '../util/formato'
import { describirHerramienta } from '../util/herramientas'

function Evaluacion({ r }: { r: RespuestaEvaluada }) {
  if (!r.respondida) return <span className="eval vacia">{t('eval.sinResponder')}</span>
  if (r.cumple === true) return <span className="eval si">{t('eval.cumple')}</span>
  if (r.cumple === false) return <span className="eval no">{t('eval.noCumple')}</span>
  return <span className="eval duda">{t('eval.dudosa')}</span>
}

function DecisionManual({ c }: { c: Detalle }) {
  const cola = useQueryClient()
  const [motivo, setMotivo] = useState('')
  const decidir = useMutation({
    mutationFn: (resultado: 'avanza' | 'descarta') => api.decidir(c.id, resultado, motivo.trim()),
    onSuccess: () => {
      setMotivo('')
      cola.invalidateQueries({ queryKey: ['candidato', c.id] })
      cola.invalidateQueries({ queryKey: ['candidatos'] })
      cola.invalidateQueries({ queryKey: ['resumen'] })
    },
  })
  return (
    <section className="tarjeta decidir">
      <h2>{t('dec.titulo')}</h2>
      <p className="tenue">
        {c.estado === 'escalado'
          ? t('dec.escalado')
          : t('dec.corregir')}
      </p>
      <textarea
        className="campo"
        placeholder={t('dec.motivo')}
        value={motivo}
        onChange={(e) => setMotivo(e.target.value)}
        maxLength={1000}
      />
      <div className="botones">
        <button className="boton ok" disabled={!motivo.trim() || decidir.isPending} onClick={() => decidir.mutate('avanza')}>
          {t('dec.avanza')}
        </button>
        <button className="boton peligro" disabled={!motivo.trim() || decidir.isPending} onClick={() => decidir.mutate('descarta')}>
          {t('dec.descartar')}
        </button>
      </div>
      {decidir.isError && <p className="error">{decidir.error.message}</p>}
    </section>
  )
}

export default function DetalleCandidato() {
  useIdioma()
  const id = Number(useParams().id)
  const navegar = useNavigate()
  const cola = useQueryClient()
  const [confirmar, setConfirmar] = useState(false)
  const consulta = useQuery({ queryKey: ['candidato', id], queryFn: () => api.candidato(id) })
  const eliminar = useMutation({
    mutationFn: () => api.eliminar(id),
    onSuccess: () => {
      cola.invalidateQueries({ queryKey: ['candidatos'] })
      cola.invalidateQueries({ queryKey: ['resumen'] })
      navegar('/panel')
    },
  })

  if (consulta.isPending) return <p className="tenue">{t('comun.cargando')}</p>
  if (consulta.isError) return <p className="error">{consulta.error.message}</p>
  const c = consulta.data
  // Text of each question by id, to describe the agent's actions with the real question
  const preguntas = new Map(c.respuestas.map((r) => [r.pregunta_id, r.pregunta]))

  return (
    <div className="pagina">
      <div className="cabecera-detalle">
        <div>
          <Link to="/panel" className="tenue">
            {t('det.volver')}
          </Link>
          <h1>{c.nombre || t('comun.candidatoN', { id: c.id })}</h1>
          <div className="tenue">
            {c.vacante.titulo} · {c.contacto || t('det.sinContacto')} · {fechaHora(c.creado_en)}
          </div>
          <div className="linea-sueldo">
            {t('det.sueldoDeseado')} <SueldoDeseado s={c.sueldo} detalle />
          </div>
        </div>
        <div className="fila-controles">
          <span className={`estado ${c.estado}`}>{nombreEstado(c.estado)}</span>
          {confirmar ? (
            <>
              <span className="tenue">{t('det.confirmar')}</span>
              <button className="boton peligro chico" onClick={() => eliminar.mutate()} disabled={eliminar.isPending}>
                {t('det.siEliminar')}
              </button>
              <button className="boton chico" onClick={() => setConfirmar(false)}>
                {t('comun.cancelar')}
              </button>
            </>
          ) : (
            <button className="boton chico" onClick={() => setConfirmar(true)}>
              {t('comun.eliminar')}
            </button>
          )}
        </div>
      </div>

      <div className="detalle">
        <div className="columna">
          <section>
            <h2>{t('det.respuestas')}</h2>
            <div className="tabla-envoltura">
              <table className="tabla">
                <thead>
                  <tr>
                    <th>{t('det.pregunta')}</th>
                    <th>{t('det.respuesta')}</th>
                    <th>{t('det.evaluacion')}</th>
                  </tr>
                </thead>
                <tbody>
                  {c.respuestas.map((r) => (
                    <tr key={r.pregunta_id}>
                      <td className="largo">
                        {r.pregunta}
                        {r.eliminatoria && <span className="etiqueta-chica fuerte">{t('det.eliminatoria')}</span>}
                        <div className="tenue">{t('det.criterio', { criterio: r.criterio })}</div>
                      </td>
                      <td>{r.respuesta ?? '—'}</td>
                      <td>
                        <Evaluacion r={r} />
                        {r.justificacion && <div className="tenue">{r.justificacion}</div>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="tarjeta">
            <h2>{t('det.conversacion')}</h2>
            <div className="transcripcion">
              {c.conversacion.length === 0 && <p className="tenue">{t('det.sinMensajes')}</p>}
              {c.conversacion.map((e, i) =>
                e.tipo === 'mensaje' ? (
                  <div key={i} className={`burbuja ${e.rol}`}>
                    {e.texto}
                  </div>
                ) : (
                  <p key={i} className="evento-herramienta">
                    {describirHerramienta(e.nombre, e.argumentos, e.resultado, preguntas)}
                  </p>
                ),
              )}
            </div>
          </section>
        </div>

        <div className="columna">
          <DecisionManual c={c} />

          <section className="tarjeta">
            <h2>{t('det.entrevista')}</h2>
            {c.entrevista ? (
              <p>
                <strong>{fechaHora(c.entrevista.inicio)}</strong>
                <br />
                <span className="tenue">{t('det.con', { nombre: c.entrevista.entrevistador })}</span>
              </p>
            ) : (
              <p className="tenue">{t('det.sinEntrevista')}</p>
            )}
          </section>

          <section className="tarjeta">
            <h2>{t('det.decisiones')}</h2>
            {c.decisiones.length === 0 ? (
              <p className="tenue">{t('det.sinDecisiones')}</p>
            ) : (
              <ol className="linea-tiempo">
                {c.decisiones.map((d, i) => (
                  <li key={i}>
                    <strong>{nombreResultado(d.resultado)}</strong>
                    <div className="meta">
                      {nombreOrigen(d.origen)} · {fechaHora(d.creada_en)}
                    </div>
                    {d.motivos.map((m) => (
                      <div key={m}>{m}</div>
                    ))}
                  </li>
                ))}
              </ol>
            )}
          </section>
        </div>
      </div>
    </div>
  )
}
