# Job Agent

## Run with Docker

The Docker setup runs the FastAPI API and the built frontend in separate
containers. The frontend is available at `http://localhost:8080`; API requests
are routed through the frontend container. SQLite data and uploaded files are
stored in the persistent `job-agent-data` Docker volume.

1. Install Docker Desktop (or Docker Engine with the Compose plugin).
2. Create the required application secret and local environment file:

   ```sh
   python scripts/gen_env.py
   ```

   Keep the generated `PII_ENCRYPTION_KEY` safe and backed up; losing it makes
   encrypted personal data unreadable. `.env` is not included in the Docker
   build context or Git.
3. Build and start both containers:

   ```sh
   docker compose up --build
   ```

4. Open `http://localhost:8080`. Stop the containers with `Ctrl+C`, or run
   `docker compose down` in another terminal.

To configure optional resume parsing, set `GEMINI_API_KEY` and `GEMINI_MODEL`
in `.env` before starting. The named volume preserves app data across
container rebuilds and restarts. To remove it, run `docker compose down -v`;
this permanently deletes the stored database and uploads.

## Run locally

See [frontend/README.md](frontend/README.md) for the frontend workflow. The
backend can be started with
`uvicorn backend.main:create_app --factory --reload` after installing
`requirements.txt` and creating `.env` with `python scripts/gen_env.py`.
