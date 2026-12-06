// App layout: minimal header (brand, active model and language), the content and
// a floating "dock" at the bottom with the sections. The dock is part of the flow (it does not overlap), so it
// never covers the chat text box. Styles in src/index.css (Dock and Idioma sections).

import { useQuery } from '@tanstack/react-query'
import { NavLink, Outlet, useLocation } from 'react-router'
import { api } from '../api/cliente'
import { cambiarIdioma, IDIOMAS, t, useIdioma } from '../i18n/idioma'
import type { Clave } from '../i18n/textos'

// Stroke icons (viewBox 24×24); color and stroke width are set by CSS (.dock svg).
const enlaces: { a: string; texto: Clave; exacto: boolean; icono: string }[] = [
  {
    a: '/',
    texto: 'nav.postulacion',
    exacto: false,
    icono: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M12 18v-6M9 15h6',
  },
  {
    a: '/panel',
    texto: 'nav.candidatos',
    exacto: false,
    icono:
      'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75',
  },
  {
    a: '/entrevistas',
    texto: 'nav.entrevistas',
    exacto: true,
    icono:
      'M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM9 16l2 2 4-4',
  },
  {
    a: '/vacantes',
    texto: 'nav.vacantes',
    exacto: false,
    icono:
      'M16 20V4a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16M4 6h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2z',
  },
]

function nombreModelo(modelo: string): string {
  return modelo === 'local' || modelo === 'ollama' || modelo === 'gemini' ? t(`modelo.${modelo}`) : modelo
}

function SelectorIdioma() {
  const idioma = useIdioma()
  return (
    <div className="idioma" role="group" aria-label={t('idioma.etiqueta')}>
      {IDIOMAS.map((i) => (
        <button key={i} type="button" lang={i} aria-pressed={idioma === i} onClick={() => cambiarIdioma(i)}>
          {i.toUpperCase()}
        </button>
      ))}
    </div>
  )
}

export function Layout() {
  useIdioma()
  // /salud reports which model adapter is wired in the backend.
  const salud = useQuery({ queryKey: ['salud'], queryFn: api.salud })
  const { pathname } = useLocation()

  return (
    <div className="layout">
      <header className="barra">
        {/* data-inicial: the stamp letter (P / S depending on the language), drawn by CSS */}
        <span className="marca" data-inicial={t('marca').charAt(0)}>
          {t('marca')}
        </span>
        <div className="barra-derecha">
          {/* The colored dot repeats the text status: color is never the only signal */}
          <span className={`insignia ${salud.isError ? 'sin-conexion' : salud.data ? '' : 'conectando'}`}>
            {salud.isError
              ? t('api.sinConexion')
              : salud.data
                ? nombreModelo(salud.data.modelo)
                : t('api.conectando')}
          </span>
          <SelectorIdioma />
        </div>
      </header>
      <main className="contenido">
        <Outlet />
      </main>
      <nav className="dock" aria-label={t('nav.secciones')}>
        {enlaces.map((e) => (
          <NavLink
            key={e.a}
            to={e.a}
            end={e.exacto}
            // "Postulación" also stays active on /c/:id, but not in the other sections
            className={({ isActive }) =>
              (e.a === '/' ? pathname === '/' || pathname.startsWith('/c/') : isActive)
                ? 'active'
                : ''
            }
          >
            <svg viewBox="0 0 24 24" aria-hidden>
              <path d={e.icono} />
            </svg>
            <span>{t(e.texto)}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  )
}
