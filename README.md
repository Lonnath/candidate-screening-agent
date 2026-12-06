# Candidate screening agent

## Problem

Screening candidates by hand takes time. This agent talks to the candidate, answers questions
about the job opening, asks the screening questions and decides whether the candidate
**advances, is rejected or is escalated to a person**. If they advance, it schedules the
interview in the same chat, with no double bookings. The recruiter reviews everything in a panel
and decides borderline cases manually.

## Domain

- **Job opening:** title, description, salary range, time zone and interview schedule (days, time
  slots and duration). It has two kinds of screening questions:
  - **Knockout:** if not met, the candidate is rejected.
  - **Nice-to-have:** they add to the profile but never reject on their own.
- **Rule per question:** each question stores an explicit rule used to evaluate the answer
  without relying on the model (`dominio/evaluacion.py`):

  | Type | Example | Met when |
  |---|---|---|
  | `minimo` | 2 years of Python | the amount is ≥ the value |
  | `maximo` | 30 days to start | the time frame is ≤ the value |
  | `si_no` | Do you know SQL? | the answer is the expected one |
  | `nivel` | Intermediate English | basic < intermediate < advanced reaches the minimum |
  | `rango` | USD 1,500–2,500 | the monthly amount falls within the range |

  Each evaluation yields **met**, **not met** or **uncertain** (when the answer does not allow the
  rule to be applied with certainty).
- **Candidate:** goes through the states `en_conversacion → avanza | descartado | escalado`.
- **Interview:** a time slot within the opening's schedule, booked for a candidate who advanced.

Sample opening: **Python Backend Developer** (remote, Latin America), with 3 knockout questions
(≥ 2 years of Python, SQL, start within ≤ 30 days) and 2 nice-to-have ones (intermediate English,
salary expectation within USD 1,500–2,500).

## Business rules

1. **The model converses; the rules decide.** The model records what the candidate answers; the
   evaluation and final decision are made by `dominio/decision.py`, in this order:
   1. If any answer is missing or uncertain → **escalate** (never reject with doubts).
   2. If any knockout question is not met → **reject**.
   3. Otherwise → **advance**; unmet nice-to-have questions are kept as informational reasons.
2. **An opening without screening questions** cannot be decided: the candidate is escalated.
3. **No double bookings.** An `EXCLUDE USING gist` constraint on `(interviewer, time slot)`
   prevents overlapping interviews, even when two candidates book at the same moment.
4. **Process privacy.** The candidate only sees conversation text; evaluations, criteria, rules
   and tools used are only visible in the recruiter panel.
5. **History is protected.** An opening with applications cannot be deleted (it is deactivated
   and stops receiving candidates), and a question that already has answers cannot be removed,
   only edited.
6. **Manual decision.** The recruiter can change any candidate's state; it is recorded alongside
   the automatic decisions.

## Conversation flow

1. The candidate applies to an active opening and the chat begins.
2. The agent answers questions about the opening and asks the screening questions.
3. Each answer is recorded with its evaluation (met, not met, uncertain).
4. Once the required answers are in, the rules decide the state.
5. If the candidate advances, the agent offers free slots from the schedule and books the chosen
   interview.
6. If the candidate asks to speak with a person or the conversation exceeds the step limit, it is
   escalated.

## Architecture

Stack: **Python 3.12, Flask, PostgreSQL (SQLAlchemy + Flask-Migrate), Pydantic**; interchangeable
model: **rule-based local**, **Ollama** (local LLM) or **Gemini**.
Frontend: **React + Vite + TypeScript** (React Router, React Query).

```
src/preseleccion/
├── dominio/          decision, answer evaluation and scheduling: pure logic (no Flask, DB or LLM)
├── agente/           tool-calling loop, neutral message format, ModeloAgente port
│   └── modelos/      adapters: local (rules), ollama, gemini + crear_modelo factory
├── tools/            Pydantic schemas + handlers for each tool
├── prompts/          sistema.md and ollama.md, kept out of the code
├── api/              routes.py (candidate), panel.py (recruiter) and vacantes.py (openings CRUD)
├── models.py         openings, questions, candidates, messages, answers, decisions, interviews
├── semilla.py        sample opening
└── cli.py            `sembrar` and `chat` commands
evals/                YAML cases + runner that measures decisions and tool usage
```

- **Tool-calling loop:** the agent alternates between the model and the tools until it answers,
  with a step limit; when exceeded, it escalates.
- **Interchangeable model** behind the `ModeloAgente` port: the loop, tools and database are the
  same with rules, Ollama or Gemini.
- **Tools with validated inputs** (Pydantic): check requirements, record answer, change state,
  escalate, check available slots and book. Errors go back to the model as data so it can
  correct itself, not as exceptions.

## Recruiter panel

- Candidate summary by state and a filterable list.
- Candidate detail: answers with their evaluation, decisions (automatic and manual), full
  transcript, desired salary compared to the opening's range.
- Scheduled interviews by day.
- Openings: create, edit, activate/deactivate and delete, with their questions, rules and
  schedule.

## Agent evaluation

10 test conversations in `evals/casos/`: 3 that meet the requirements, 3 that do not, 2 ambiguous
and 2 off-topic. They measure whether the final state is correct, whether the interview was
booked when it should have been, whether the expected tools were used, and the time per
conversation.
