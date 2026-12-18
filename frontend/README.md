# Job Agent frontend

The frontend is a React, TypeScript, Vite, Tailwind CSS, TanStack Query/Table,
and shadcn/ui-style workspace. Its API request and response types mirror the
Pydantic models in `backend/schemas.py`; authentication uses the backend's
HTTP-only `session` cookie.

## Run locally

1. Start the FastAPI backend at `http://127.0.0.1:8000`.
2. From this directory, run `npm install` once and then `npm run dev`.
3. Open the Vite URL shown in the terminal (normally `http://localhost:5173`).

Vite proxies `/api/*` to the backend and removes the `/api` prefix. The default
backend configuration already allows the Vite origin. Copy `.env.example` to
`.env.local` only if you need to change `VITE_API_BASE_URL`.

The UI supports signing in or registering, viewing the authenticated job
workspace, creating a search profile, and starting a search run. Resume parsing
requires the backend's profile details and language-model configuration.

The API types in `src/lib/generated-api.ts` are generated from the backend's
FastAPI OpenAPI schema. With the backend dependencies installed, run
`npm run generate:api` after changing backend request/response models or routes.
