import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router'
import { Layout } from './componentes/Layout'
import { t, useIdioma } from './i18n/idioma'

// Each page is loaded on demand: the candidate never downloads the panel code.
const Postulacion = lazy(() => import('./paginas/Postulacion'))
const ChatCandidato = lazy(() => import('./paginas/ChatCandidato'))
const Panel = lazy(() => import('./paginas/Panel'))
const DetalleCandidato = lazy(() => import('./paginas/DetalleCandidato'))
const Entrevistas = lazy(() => import('./paginas/Entrevistas'))
const Vacantes = lazy(() => import('./paginas/Vacantes'))
const EditorVacante = lazy(() => import('./paginas/EditorVacante'))

export default function App() {
  useIdioma()
  return (
    <Suspense fallback={<p className="tenue">{t('comun.cargando')}</p>}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Postulacion />} />
          <Route path="c/:id" element={<ChatCandidato />} />
          <Route path="panel" element={<Panel />} />
          <Route path="panel/:id" element={<DetalleCandidato />} />
          <Route path="entrevistas" element={<Entrevistas />} />
          <Route path="vacantes" element={<Vacantes />} />
          <Route path="vacantes/nueva" element={<EditorVacante />} />
          <Route path="vacantes/:id" element={<EditorVacante />} />
          <Route path="vacante" element={<Navigate to="/vacantes" replace />} />
          <Route path="*" element={<p className="vacio">{t('comun.noEncontrada')}</p>} />
        </Route>
      </Routes>
    </Suspense>
  )
}
