// Candidate chat with the agent. It only shows text: the API does not send evaluations,
// criteria or tool calls (those are internal and visible in the panel).
// The UI switches language; the agent's messages stay in Spanish (they come from the backend).

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { api } from '../api/cliente'
import type { Conversacion, MensajeVisible } from '../api/tipos'
import { t, useIdioma } from '../i18n/idioma'
import { recordarConversacion } from '../util/sesion'

export default function ChatCandidato() {
  const idioma = useIdioma()
  const id = Number(useParams().id)
  const navegar = useNavigate()
  const cola = useQueryClient()
  const clave = ['conversacion', id]
  const conversacion = useQuery({ queryKey: clave, queryFn: () => api.conversacion(id) })
  const [texto, setTexto] = useState('')
  const [pendiente, setPendiente] = useState<string | null>(null) // what was sent, while it answers
  const fin = useRef<HTMLDivElement>(null)

  const enviar = useMutation({
    mutationFn: (mensaje: string) => api.enviar(id, mensaje),
    onMutate: (mensaje) => setPendiente(mensaje),
    onSuccess: (r, mensaje) => {
      // The (candidate, agent) pair is added to the cache without refetching the whole conversation.
      cola.setQueryData<Conversacion>(clave, (previa) =>
        previa
          ? {
              ...previa,
              mensajes: [
                ...previa.mensajes,
                { rol: 'candidato', texto: mensaje },
                { rol: 'agente', texto: r.respuesta },
              ] satisfies MensajeVisible[],
              opciones: r.opciones,
              cerrada: r.cerrada,
            }
          : previa,
      )
    },
    onSettled: () => setPendiente(null),
  })

  useEffect(() => {
    fin.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [conversacion.data?.mensajes.length, pendiente])

  function mandar(mensaje: string) {
    const limpio = mensaje.trim()
    if (!limpio || enviar.isPending) return
    setTexto('')
    enviar.mutate(limpio)
  }

  function alTeclear(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      mandar(texto)
    }
  }

  function nueva() {
    recordarConversacion(null)
    navegar('/')
  }

  if (conversacion.isPending) return <p className="tenue">{t('chat.cargando')}</p>
  if (conversacion.isError)
    return (
      <div className="pagina angosta">
        <p className="error">{conversacion.error.message}</p>
        <button className="boton" onClick={nueva}>
          {t('chat.deNuevo')}
        </button>
      </div>
    )

  const c = conversacion.data
  const vacia = c.mensajes.length === 0 && !pendiente

  return (
    <div className="chat-candidato">
      <div className="cabecera-chat">
        <h1>
          {c.vacante}
          {c.nombre && <span className="tenue"> · {c.nombre}</span>}
        </h1>
        <button className="boton chico" onClick={nueva}>
          {t('chat.nueva')}
        </button>
      </div>

      <div className="hilo" aria-live="polite">
        {idioma === 'en' && <p className="tenue aviso-idioma">{t('chat.avisoIdioma')}</p>}
        {vacia && <div className="burbuja agente">{t('chat.hola')}</div>}
        {c.mensajes.map((m, i) => (
          <div key={i} className={`burbuja ${m.rol}`} lang="es">
            {m.texto}
          </div>
        ))}
        {pendiente && (
          <>
            <div className="burbuja candidato">{pendiente}</div>
            <div className="escribiendo" aria-label={t('chat.escribiendo')}>
              <span />
              <span />
              <span />
            </div>
          </>
        )}
        {enviar.isError && (
          <div className="aviso error" role="alert">
            {enviar.error.message}
          </div>
        )}
        <div ref={fin} />
      </div>

      {c.opciones.length > 0 && !enviar.isPending && (
        <div className="opciones" role="group" aria-label={t('chat.horarios')}>
          {c.opciones.map((o) => (
            <button key={o.valor} className="chip" onClick={() => mandar(o.valor)}>
              {o.texto}
            </button>
          ))}
        </div>
      )}

      {c.cerrada ? (
        <div className="aviso">
          <span>{t('chat.termino')}</span>
          <Link className="boton chico" to="/" onClick={() => recordarConversacion(null)}>
            {t('chat.volver')}
          </Link>
        </div>
      ) : (
        <div className="compositor">
          <textarea
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            onKeyDown={alTeclear}
            placeholder={t('chat.placeholder')}
            maxLength={4000}
            aria-label={t('chat.mensaje')}
            autoFocus
          />
          <button className="boton primario" onClick={() => mandar(texto)} disabled={!texto.trim() || enviar.isPending}>
            {t('chat.enviar')}
          </button>
        </div>
      )}
    </div>
  )
}
