// Create or edit an opening: general details, screening questions (with their rule) and schedule.
//
// The form keeps numbers as text while they are typed and converts them on save.
// Before sending, the basics are checked (empty fields, numbers) to give clear messages; the
// full validation is done by the API (api/vacantes.py) and its errors are shown as is.

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { api } from '../api/cliente'
import type { Nivel, Regla, Unidad, VacanteCompleta, VacanteEntrada } from '../api/tipos'
import { t, useIdioma } from '../i18n/idioma'
import { describirRegla, dias, diasCortos, monedas, nombreNivel, nombreRegla, TIPOS_REGLA } from '../util/vacantes'

// --- Form state ------------------------------------------------------------------------------

type TipoRegla = Regla['tipo'] | 'ninguna'

interface ReglaForm {
  tipo: TipoRegla
  valor: string
  unidad: Unidad
  palabras: string // comma-separated
  esperado: boolean
  minimo: Nivel
  min: string
  max: string
}

interface PreguntaForm {
  clave: number // identifies the row in React (new ones have no id yet)
  id?: number
  texto: string
  criterio: string
  eliminatoria: boolean
  regla: ReglaForm
}

interface Formulario {
  titulo: string
  descripcion: string
  activa: boolean
  sueldo_min: string // empty = not published
  sueldo_max: string
  moneda: string
  entrevistador: string
  zona_horaria: string
  duracion: string
  dias: number[]
  franjas: [string, string][]
  preguntas: PreguntaForm[]
}

let siguienteClave = 1

function reglaForm(r: Regla | null): ReglaForm {
  const base: ReglaForm = {
    tipo: r?.tipo ?? 'ninguna',
    valor: '',
    unidad: 'anios',
    palabras: '',
    esperado: true,
    minimo: 'intermedio',
    min: '',
    max: '',
  }
  if (!r) return base
  switch (r.tipo) {
    case 'minimo':
      return { ...base, valor: String(r.valor), unidad: r.unidad, palabras: (r.palabras ?? []).join(', ') }
    case 'maximo':
      return { ...base, valor: String(r.valor), unidad: r.unidad }
    case 'si_no':
      return { ...base, esperado: r.esperado, palabras: (r.palabras ?? []).join(', ') }
    case 'nivel':
      return { ...base, minimo: r.minimo }
    case 'rango':
      return { ...base, min: String(r.min), max: String(r.max) }
  }
}

const numero = (s: string) => (s.trim() === '' ? NaN : Number(s.replace(',', '.')))
const lista = (s: string) => s.split(',').map((p) => p.trim()).filter(Boolean)

/** The rule ready for the API, or a message if something is missing. */
function aRegla(f: ReglaForm): Regla | null | string {
  switch (f.tipo) {
    case 'ninguna':
      return null
    case 'minimo':
    case 'maximo': {
      const valor = numero(f.valor)
      if (!(valor > 0)) return t('p.reglaCantidad')
      return f.tipo === 'minimo'
        ? { tipo: 'minimo', valor, unidad: f.unidad, palabras: lista(f.palabras) }
        : { tipo: 'maximo', valor, unidad: f.unidad }
    }
    case 'si_no':
      return { tipo: 'si_no', esperado: f.esperado, palabras: lista(f.palabras) }
    case 'nivel':
      return { tipo: 'nivel', minimo: f.minimo }
    case 'rango': {
      const min = numero(f.min)
      const max = numero(f.max)
      if (!(min >= 0) || !(max > 0)) return t('p.reglaRango')
      if (min >= max) return t('p.reglaRangoOrden')
      return { tipo: 'rango', min, max }
    }
  }
}

function preguntaVacia(): PreguntaForm {
  return {
    clave: siguienteClave++,
    texto: '',
    criterio: '',
    eliminatoria: false,
    regla: reglaForm(null),
  }
}

function formularioInicial(v?: VacanteCompleta): Formulario {
  if (!v) {
    return {
      titulo: '',
      descripcion: '',
      activa: true,
      sueldo_min: '',
      sueldo_max: '',
      moneda: 'USD',
      entrevistador: t('ed.equipo'),
      zona_horaria: Intl.DateTimeFormat().resolvedOptions().timeZone,
      duracion: '45',
      dias: [0, 1, 2, 3, 4],
      franjas: [
        ['10:00', '13:00'],
        ['15:00', '17:00'],
      ],
      preguntas: [preguntaVacia()],
    }
  }
  return {
    titulo: v.titulo,
    descripcion: v.descripcion,
    activa: v.activa,
    sueldo_min: v.sueldo_min === null ? '' : String(v.sueldo_min),
    sueldo_max: v.sueldo_max === null ? '' : String(v.sueldo_max),
    moneda: v.moneda,
    entrevistador: v.entrevistador,
    zona_horaria: v.zona_horaria,
    duracion: String(v.duracion_entrevista_min),
    dias: v.agenda.dias,
    franjas: v.agenda.franjas,
    preguntas: v.preguntas.map((p) => ({
      clave: siguienteClave++,
      id: p.id,
      texto: p.texto,
      criterio: p.criterio,
      eliminatoria: p.eliminatoria,
      regla: reglaForm(p.regla),
    })),
  }
}

/** Converts the form into what the API accepts, or returns the list of problems. */
function aEntrada(f: Formulario): VacanteEntrada | string[] {
  const problemas: string[] = []
  if (!f.titulo.trim()) problemas.push(t('p.titulo'))
  if (!f.descripcion.trim()) problemas.push(t('p.descripcion'))
  if (!f.entrevistador.trim()) problemas.push(t('p.entrevistador'))
  if (!f.zona_horaria.trim()) problemas.push(t('p.zona'))
  const duracion = numero(f.duracion)
  if (!Number.isInteger(duracion) || duracion < 15 || duracion > 240)
    problemas.push(t('p.duracion'))
  const sueldoMin = f.sueldo_min.trim() === '' ? null : numero(f.sueldo_min)
  const sueldoMax = f.sueldo_max.trim() === '' ? null : numero(f.sueldo_max)
  const entero = (s: number | null) => s === null || (Number.isInteger(s) && s >= 0)
  if (!entero(sueldoMin)) problemas.push(t('p.sueldoMinEntero'))
  if (!entero(sueldoMax)) problemas.push(t('p.sueldoMaxEntero'))
  if (sueldoMin !== null && sueldoMax !== null && sueldoMin > sueldoMax)
    problemas.push(t('p.sueldoOrden'))
  if (!/^[A-Za-z]{3}$/.test(f.moneda.trim()))
    problemas.push(t('p.moneda'))
  if (f.dias.length === 0) problemas.push(t('p.dias'))
  if (f.franjas.length === 0) problemas.push(t('p.franjas'))
  if (f.preguntas.length === 0) problemas.push(t('p.preguntas'))

  const preguntas: VacanteEntrada['preguntas'] = []
  f.preguntas.forEach((p, i) => {
    const n = i + 1
    if (!p.texto.trim()) problemas.push(t('p.preguntaTexto', { n }))
    if (!p.criterio.trim()) problemas.push(t('p.preguntaCriterio', { n }))
    const regla = aRegla(p.regla)
    if (typeof regla === 'string') problemas.push(t('p.preguntaRegla', { n, detalle: regla }))
    else
      preguntas.push({
        ...(p.id !== undefined && { id: p.id }),
        texto: p.texto,
        criterio: p.criterio,
        eliminatoria: p.eliminatoria,
        regla,
      })
  })
  if (problemas.length) return problemas

  return {
    titulo: f.titulo,
    descripcion: f.descripcion,
    activa: f.activa,
    sueldo_min: sueldoMin,
    sueldo_max: sueldoMax,
    moneda: f.moneda.trim().toUpperCase(),
    entrevistador: f.entrevistador,
    zona_horaria: f.zona_horaria.trim(),
    duracion_entrevista_min: duracion,
    agenda: { dias: [...f.dias].sort((a, b) => a - b), franjas: f.franjas },
    preguntas,
  }
}

const ZONAS = Intl.supportedValuesOf('timeZone')

// --- Components ----------------------------------------------------------------------------

function CamposRegla({ r, cambiar }: { r: ReglaForm; cambiar: (r: ReglaForm) => void }) {
  const poner = (c: Partial<ReglaForm>) => cambiar({ ...r, ...c })
  const vista = aRegla(r)

  return (
    <div className="regla-editor">
      <label>
        {t('ed.evaluacion')}
        <select
          className="campo"
          value={r.tipo}
          onChange={(e) => {
            const tipo = e.target.value as TipoRegla
            poner({ tipo, unidad: tipo === 'maximo' ? 'dias' : 'anios' })
          }}
        >
          <option value="ninguna">{t('ed.sinRegla')}</option>
          {TIPOS_REGLA.map((tipo) => (
            <option key={tipo} value={tipo}>
              {nombreRegla(tipo)}
            </option>
          ))}
        </select>
      </label>

      {(r.tipo === 'minimo' || r.tipo === 'maximo') && (
        <>
          <label>
            {r.tipo === 'minimo' ? t('ed.minimo') : t('ed.maximo')}
            <input className="campo" inputMode="decimal" value={r.valor} onChange={(e) => poner({ valor: e.target.value })} />
          </label>
          <label>
            {t('ed.unidad')}
            <select className="campo" value={r.unidad} onChange={(e) => poner({ unidad: e.target.value as Unidad })}>
              <option value="anios">{t('unidad.anios')}</option>
              <option value="dias">{t('unidad.dias')}</option>
            </select>
          </label>
        </>
      )}
      {r.tipo === 'si_no' && (
        <label>
          {t('ed.esperada')}
          <select
            className="campo"
            value={r.esperado ? 'si' : 'no'}
            onChange={(e) => poner({ esperado: e.target.value === 'si' })}
          >
            <option value="si">{t('ed.si')}</option>
            <option value="no">{t('ed.no')}</option>
          </select>
        </label>
      )}
      {(r.tipo === 'minimo' || r.tipo === 'si_no') && (
        <label className="ancho">
          {r.tipo === 'minimo' ? t('ed.palabrasTema') : t('ed.palabrasSi')}
          <input
            className="campo"
            placeholder={r.tipo === 'minimo' ? 'python, django' : 'postgresql, mysql'}
            value={r.palabras}
            onChange={(e) => poner({ palabras: e.target.value })}
          />
        </label>
      )}
      {r.tipo === 'nivel' && (
        <label>
          {t('ed.nivelMinimo')}
          <select className="campo" value={r.minimo} onChange={(e) => poner({ minimo: e.target.value as Nivel })}>
            {(['basico', 'intermedio', 'avanzado'] as Nivel[]).map((n) => (
              <option key={n} value={n}>
                {nombreNivel(n)}
              </option>
            ))}
          </select>
        </label>
      )}
      {r.tipo === 'rango' && (
        <>
          <label>
            {t('ed.montoMin')}
            <input className="campo" inputMode="decimal" value={r.min} onChange={(e) => poner({ min: e.target.value })} />
          </label>
          <label>
            {t('ed.montoMax')}
            <input className="campo" inputMode="decimal" value={r.max} onChange={(e) => poner({ max: e.target.value })} />
          </label>
        </>
      )}

      <p className={`vista-regla ancho ${typeof vista === 'string' ? 'error' : ''}`}>
        {typeof vista === 'string' ? t('ed.falta', { detalle: vista }) : describirRegla(vista)}
      </p>
    </div>
  )
}

function EditorPregunta({
  p,
  i,
  total,
  cambiar,
  mover,
  quitar,
}: {
  p: PreguntaForm
  i: number
  total: number
  cambiar: (p: PreguntaForm) => void
  mover: (destino: number) => void
  quitar: () => void
}) {
  return (
    <li className="tarjeta editor-pregunta">
      <div className="cabeza-pregunta">
        <span className="numero-pregunta">{i + 1}</span>
        <label className="interruptor">
          <input
            type="checkbox"
            checked={p.eliminatoria}
            onChange={(e) => cambiar({ ...p, eliminatoria: e.target.checked })}
          />
          {t('ed.eliminatoria')}
        </label>
        <span className="tenue nota-pregunta">
          {p.eliminatoria ? t('ed.siNoCumple') : t('ed.deseable')}
        </span>
        <div className="botones-pregunta">
          <button type="button" className="boton chico" disabled={i === 0} onClick={() => mover(i - 1)} aria-label={t('ed.subir')}>
            ↑
          </button>
          <button type="button" className="boton chico" disabled={i === total - 1} onClick={() => mover(i + 1)} aria-label={t('ed.bajar')}>
            ↓
          </button>
          <button type="button" className="boton chico peligro-suave" disabled={total === 1} onClick={quitar}>
            {t('comun.quitar')}
          </button>
        </div>
      </div>
      <label>
        {t('ed.textoPregunta')}
        <input
          className="campo"
          maxLength={500}
          placeholder={t('ed.textoEj')}
          value={p.texto}
          onChange={(e) => cambiar({ ...p, texto: e.target.value })}
        />
      </label>
      <label>
        {t('ed.criterio')}
        <input
          className="campo"
          maxLength={500}
          placeholder={t('ed.criterioEj')}
          value={p.criterio}
          onChange={(e) => cambiar({ ...p, criterio: e.target.value })}
        />
      </label>
      <CamposRegla r={p.regla} cambiar={(regla) => cambiar({ ...p, regla })} />
    </li>
  )
}

function FormularioVacante({ vacante }: { vacante?: VacanteCompleta }) {
  const { frecuentes, todas } = monedas()
  const nombresDias = dias()
  const cortos = diasCortos()
  const [f, setF] = useState<Formulario>(() => formularioInicial(vacante))
  const [problemas, setProblemas] = useState<string[]>([])
  const navegar = useNavigate()
  const cliente = useQueryClient()
  const poner = (c: Partial<Formulario>) => setF((x) => ({ ...x, ...c }))

  const guardar = useMutation({
    mutationFn: (datos: VacanteEntrada) =>
      vacante ? api.editarVacante(vacante.id, datos) : api.crearVacante(datos),
    onSuccess: () => {
      cliente.invalidateQueries({ queryKey: ['vacantes-panel'] })
      cliente.invalidateQueries({ queryKey: ['vacantes'] })
      if (vacante) cliente.invalidateQueries({ queryKey: ['vacante', vacante.id] })
      navegar('/vacantes')
    },
  })

  function enviar(e: FormEvent) {
    e.preventDefault()
    const entrada = aEntrada(f)
    if (Array.isArray(entrada)) {
      setProblemas(entrada)
      return
    }
    setProblemas([])
    guardar.mutate(entrada)
  }

  const cambiarPregunta = (i: number, p: PreguntaForm) =>
    poner({ preguntas: f.preguntas.map((x, j) => (j === i ? p : x)) })
  const moverPregunta = (desde: number, hasta: number) => {
    const preguntas = [...f.preguntas]
    const [p] = preguntas.splice(desde, 1)
    preguntas.splice(hasta, 0, p)
    poner({ preguntas })
  }
  const cambiarFranja = (i: number, lado: 0 | 1, valor: string) =>
    poner({
      franjas: f.franjas.map((fr, j) =>
        j === i ? (lado === 0 ? [valor, fr[1]] : [fr[0], valor]) : fr,
      ),
    })

  return (
    <form className="pagina angosta editor-vacante" onSubmit={enviar} noValidate>
      <div className="cabecera-detalle">
        <div>
          <Link to="/vacantes" className="tenue">
            {t('ed.volver')}
          </Link>
          <h1>{vacante ? t('ed.editar', { titulo: vacante.titulo }) : t('ed.nueva')}</h1>
          {vacante && vacante.postulaciones > 0 && (
            <p className="tenue">{t('ed.conPostulaciones', { n: vacante.postulaciones })}</p>
          )}
        </div>
      </div>

      <section className="tarjeta seccion-editor">
        <h2>{t('ed.generales')}</h2>
        <label>
          {t('ed.titulo')}
          <input className="campo" maxLength={200} value={f.titulo} onChange={(e) => poner({ titulo: e.target.value })} />
        </label>
        <label>
          {t('ed.descripcion')}
          <textarea
            className="campo"
            rows={6}
            maxLength={5000}
            placeholder={t('ed.descripcionEj')}
            value={f.descripcion}
            onChange={(e) => poner({ descripcion: e.target.value })}
          />
        </label>
        <div className="campo-grupo">
          <span>{t('ed.sueldo')}</span>
          <div className="campos-sueldo">
            <label>
              {t('ed.minimo')}
              <input className="campo" inputMode="numeric" placeholder="1500" value={f.sueldo_min} onChange={(e) => poner({ sueldo_min: e.target.value.replace(/\D/g, '') })} />
            </label>
            <label>
              {t('ed.maximo')}
              <input className="campo" inputMode="numeric" placeholder="2500" value={f.sueldo_max} onChange={(e) => poner({ sueldo_max: e.target.value.replace(/\D/g, '') })} />
            </label>
            <label>
              {t('ed.moneda')}
              <select className="campo" value={f.moneda} onChange={(e) => poner({ moneda: e.target.value })}>
                <optgroup label={t('ed.frecuentes')}>
                  {frecuentes.map((m) => (
                    <option key={m.codigo} value={m.codigo}>
                      {m.codigo} · {m.nombre}
                    </option>
                  ))}
                </optgroup>
                <optgroup label={t('ed.todasMonedas')}>
                  {todas.map((m) => (
                    <option key={m.codigo} value={m.codigo}>
                      {m.codigo} · {m.nombre}
                    </option>
                  ))}
                </optgroup>
                {/* A stored currency this browser does not know is not lost */}
                {!todas.some((m) => m.codigo === f.moneda) && <option value={f.moneda}>{f.moneda}</option>}
              </select>
            </label>
          </div>
        </div>
        <label className="interruptor">
          <input type="checkbox" checked={f.activa} onChange={(e) => poner({ activa: e.target.checked })} />
          {t('ed.activa')}
        </label>
      </section>

      <section className="seccion-editor">
        <div className="cabecera-seccion">
          <h2>{t('ed.preguntas')}</h2>
          <span className="tenue">{t('ed.preguntasNota')}</span>
        </div>
        <ol className="lista-preguntas">
          {f.preguntas.map((p, i) => (
            <EditorPregunta
              key={p.clave}
              p={p}
              i={i}
              total={f.preguntas.length}
              cambiar={(nueva) => cambiarPregunta(i, nueva)}
              mover={(destino) => moverPregunta(i, destino)}
              quitar={() => poner({ preguntas: f.preguntas.filter((_, j) => j !== i) })}
            />
          ))}
        </ol>
        <button
          type="button"
          className="boton"
          disabled={f.preguntas.length >= 15}
          onClick={() => poner({ preguntas: [...f.preguntas, preguntaVacia()] })}
        >
          {t('ed.agregarPregunta')}
        </button>
      </section>

      <section className="tarjeta seccion-editor">
        <h2>{t('ed.agenda')}</h2>
        <div className="formulario">
          <label>
            {t('ed.entrevistador')}
            <input className="campo" maxLength={200} value={f.entrevistador} onChange={(e) => poner({ entrevistador: e.target.value })} />
          </label>
          <label>
            {t('ed.duracion')}
            <input className="campo" inputMode="numeric" value={f.duracion} onChange={(e) => poner({ duracion: e.target.value })} />
          </label>
          <label>
            {t('ed.zona')}
            <input
              className="campo"
              list="zonas-horarias"
              value={f.zona_horaria}
              onChange={(e) => poner({ zona_horaria: e.target.value })}
            />
            <datalist id="zonas-horarias">
              {ZONAS.map((z) => (
                <option key={z} value={z} />
              ))}
            </datalist>
          </label>
        </div>
        <div className="campo-grupo">
          <span>{t('ed.dias')}</span>
          <div className="dias" role="group" aria-label={t('ed.diasAria')}>
            {cortos.map((d, i) => {
              const activo = f.dias.includes(i)
              return (
                <button
                  key={i}
                  type="button"
                  title={nombresDias[i]}
                  aria-pressed={activo}
                  className={`chip ${activo ? 'activo' : ''}`}
                  onClick={() => poner({ dias: activo ? f.dias.filter((x) => x !== i) : [...f.dias, i] })}
                >
                  {d}
                </button>
              )
            })}
          </div>
        </div>
        <div className="campo-grupo">
          <span>{t('ed.franjas')}</span>
          {f.franjas.map(([a, b], i) => (
            <div className="franja" key={i}>
              <input type="time" className="campo" value={a} aria-label={t('ed.inicioFranja', { n: i + 1 })} onChange={(e) => cambiarFranja(i, 0, e.target.value)} />
              <span>{t('ed.a')}</span>
              <input type="time" className="campo" value={b} aria-label={t('ed.finFranja', { n: i + 1 })} onChange={(e) => cambiarFranja(i, 1, e.target.value)} />
              <button
                type="button"
                className="boton chico peligro-suave"
                disabled={f.franjas.length === 1}
                onClick={() => poner({ franjas: f.franjas.filter((_, j) => j !== i) })}
              >
                {t('comun.quitar')}
              </button>
            </div>
          ))}
          <button
            type="button"
            className="boton chico"
            disabled={f.franjas.length >= 6}
            onClick={() => poner({ franjas: [...f.franjas, ['09:00', '12:00']] })}
          >
            {t('ed.agregarFranja')}
          </button>
        </div>
      </section>

      {(problemas.length > 0 || guardar.isError) && (
        <div className="aviso error" role="alert">
          <div>
            {problemas.length > 0 ? (
              <ul className="problemas">
                {problemas.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            ) : (
              guardar.error?.message
            )}
          </div>
        </div>
      )}

      <div className="acciones-editor">
        <Link className="boton" to="/vacantes">
          {t('comun.cancelar')}
        </Link>
        <button className="boton primario" disabled={guardar.isPending}>
          {guardar.isPending ? t('ed.guardando') : vacante ? t('ed.guardar') : t('ed.crear')}
        </button>
      </div>
    </form>
  )
}

export default function EditorVacante() {
  useIdioma()
  const { id } = useParams()
  const numeroId = id ? Number(id) : undefined
  const consulta = useQuery({
    queryKey: ['vacante', numeroId],
    queryFn: () => api.vacante(numeroId!),
    enabled: numeroId !== undefined,
  })

  if (numeroId === undefined) return <FormularioVacante />
  if (consulta.isPending) return <p className="tenue">{t('comun.cargando')}</p>
  if (consulta.isError) return <p className="error">{consulta.error.message}</p>
  // key: when navigating from one opening to another, the form resets with the new data
  return <FormularioVacante key={consulta.data.id} vacante={consulta.data} />
}
