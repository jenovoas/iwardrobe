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
