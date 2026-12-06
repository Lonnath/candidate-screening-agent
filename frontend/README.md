# Frontend: Candidate screening

Candidate chat and recruiter panel. **React 19 + Vite + TypeScript**, with React Router and
React Query.

## Structure

```
src/
├── api/
│   ├── cliente.ts          calls to the Flask API (candidate and panel)
│   └── tipos.ts            types for each response
├── componentes/
│   ├── Layout.tsx          header (with the ES | EN switch) + floating section dock
│   └── SueldoDeseado.tsx   desired salary and its comparison with the range
├── i18n/
│   ├── textos.ts           UI texts in Spanish and English
│   └── idioma.ts           current language, t() and useIdioma()
├── paginas/
│   ├── Postulacion.tsx     job opening and application form
│   ├── ChatCandidato.tsx   chat with the agent and time-slot buttons
│   ├── Panel.tsx           summary by state and candidate list
│   ├── DetalleCandidato.tsx evaluated answers, decisions, conversation, manual decision
│   ├── Entrevistas.tsx     scheduled interviews by day
│   ├── Vacantes.tsx        list of openings: activate/deactivate, delete
│   └── EditorVacante.tsx   create/edit: details, questions with their rule, schedule
├── util/                   date formatting and ongoing conversation
├── App.tsx                 routes (lazy-loaded pages)
└── main.tsx                QueryClient + BrowserRouter
```

| Route | Page |
|---|---|
| `/` | Application |
| `/c/:id` | Candidate chat |
| `/panel` · `/panel/:id` | Candidates · detail |
| `/entrevistas` | Interviews |
| `/vacantes` · `/vacantes/nueva` · `/vacantes/:id` | Openings · new · edit |

## Language (Spanish / English)

The **ES | EN** button in the header switches the whole UI. The choice is saved in the browser
(`localStorage`); the first time, the browser's language is used.

- `i18n/textos.ts`: one object per language. `en` is typed with the keys of `es`, so a missing or
  extra translation does not compile.
- `t('clave', { variable })` translates; `useIdioma()` re-renders the page when the language
  changes.
- Dates, amounts, weekdays and currency names come from `Intl` in the chosen language.
- **Not translated:** data (title, description and questions of an opening, decision reasons),
  the agent's chat messages and API errors: they come from the backend in Spanish.
