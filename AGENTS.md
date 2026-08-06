# AGENTS.md — iWARDROBE v3.0

Plataforma de espejo virtual inteligente (smart mirror): asistente de voz ARIA, virtual try-on con MediaPipe, recomendaciones de outfits con IA. Monorepo con backend Python y frontend Next.js.

## Stack
- **Monorepo:** `apps/api` (FastAPI/Python) + `apps/web` (Next.js 15/TS) + `packages/` (compartido).
- **Backend:** FastAPI, SQLAlchemy, Pydantic, Alembic (migraciones), JWT auth, PostgreSQL.
- **Frontend:** Next.js 15, React 18, TypeScript, Tailwind CSS, MediaPipe (pose/hand), Web Speech API, Canvas API.
- **AI/ML:** MediaPipe (computer vision), recommendation engine propio, OpenAI API opcional.
- **DevOps:** Docker, Docker Compose, GitHub Actions.

## Estructura
- `apps/api/` — `app/` (main.py, models/, schemas/, routes/, services/), tests/, migrations/ (Alembic)
- `apps/web/` — `app/` (auth/, dashboard/, wardrobe/), components/ (ARIA/, VirtualTryOn/, Widgets/), lib/, hooks/

## Comandos
Backend (`cd apps/api`):
- `python -m venv venv && source venv/bin/activate`
- `pip install -r requirements.txt`
- `alembic upgrade head` — migraciones
- `python -m uvicorn app.main:app --reload` — dev (http://localhost:8000/docs)
- `pytest` / `pytest -k "test_auth"`

Frontend (`cd apps/web`):
- `npm install`
- `npm run dev` — dev (http://localhost:3000)
- `npm run build` / `npm test` / `npm run test:e2e` (Playwright) / `npm run lint`

## Variables de entorno
- Backend `apps/api/.env`: `DATABASE_URL`, `SECRET_KEY`, `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `OPENAI_API_KEY` (opcional), `AWS_*` (opcional, storage).
- Frontend `apps/web/.env.local`: `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_APP_NAME`.

## Notas para agentes
- Dos runtimes distintos (Python + Node): levantar ambos para dev completo.
- La cámara/micrófono (MediaPipe, Web Speech) solo funcionan en navegador con HTTPS o localhost.
- Autor en README: Juan Novoa (@jenovoas).

<!-- code-review-graph MCP tools -->
## MCP Tools: code-review-graph

**IMPORTANT: This project has a knowledge graph. ALWAYS use the
code-review-graph MCP tools BEFORE using Grep/Glob/Read to explore
the codebase.** The graph is faster, cheaper (fewer tokens), and gives
you structural context (callers, dependents, test coverage) that file
scanning cannot.

### When to use graph tools FIRST

- **Exploring code**: `semantic_search_nodes_tool` or `query_graph_tool` instead of Grep
- **Understanding impact**: `get_impact_radius_tool` instead of manually tracing imports
- **Code review**: `detect_changes_tool` + `get_review_context_tool` instead of reading entire files
- **Finding relationships**: `query_graph_tool` with callers_of/callees_of/imports_of/tests_for
- **Architecture questions**: `get_architecture_overview_tool` + `list_communities_tool`

Fall back to Grep/Glob/Read **only** when the graph doesn't cover what you need.

### Key Tools

| Tool | Use when |
| ------ | ---------- |
| `detect_changes_tool` | Reviewing code changes — gives risk-scored analysis |
| `get_review_context_tool` | Need source snippets for review — token-efficient |
| `get_impact_radius_tool` | Understanding blast radius of a change |
| `get_affected_flows_tool` | Finding which execution paths are impacted |
| `query_graph_tool` | Tracing callers, callees, imports, tests, dependencies |
| `semantic_search_nodes_tool` | Finding functions/classes by name or keyword |
| `get_architecture_overview_tool` | Understanding high-level codebase structure |
| `refactor_tool` | Planning renames, finding dead code |

### Workflow

1. The graph auto-updates on file changes (via hooks).
2. Use `detect_changes_tool` for code review.
3. Use `get_affected_flows_tool` to understand impact.
4. Use `query_graph_tool` pattern="tests_for" to check coverage.
