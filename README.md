# Quillwork

Multi-user LinkedIn post automation: Gemini writes drafts in your voice before each scheduled slot, you approve, edit, regenerate or skip them in the web app or Slack DM, and Quillwork publishes them to LinkedIn on your schedule.

## Stack

- `backend/`: FastAPI, async SQLAlchemy, Alembic, Postgres, background per-user scheduler, and Slack webhook integration.
- `frontend/`: React + Vite + TypeScript UI.
- `deploy/`: Production Docker Compose setup (`postgres`, `backend`, `web`, `backup`).

## Local development

```sh
# 1. Start Postgres and run backend
cd backend
docker compose up -d
cp .env.example .env            # fill in SECRET_KEY, ENCRYPTION_KEY, OAuth keys
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8010

# 2. Run frontend (in another terminal)
cd frontend
pnpm install
pnpm dev
```

Backend tests and lint:

```sh
cd backend
uv run pytest
uv run ruff check app
```

Frontend typecheck, lint, and build:

```sh
cd frontend
pnpm typecheck && pnpm lint && pnpm build
```

## Production deployment (`deploy/`)

```sh
cd deploy
cp .env.example .env            # fill in POSTGRES_PASSWORD, PUBLIC_URL, SECRET_KEY, ENCRYPTION_KEY, OAuth keys
docker compose up -d --build
```

Put an HTTPS reverse proxy (such as Caddy) in front of `127.0.0.1:${WEB_PORT:-8090}`.

To assign a Gemini API key to a specific user from the server:

```sh
cd deploy
docker compose exec backend python -m app.cli set-gemini-key --email friend@example.com
```

## Slack setup (optional, per user in Settings)

1. Create a Slack app from [slack-app-manifest.yml](slack-app-manifest.yml) and install it to your workspace.
2. In Quillwork **Settings -> Slack**, enter your **Bot User OAuth Token** (`xoxb-...`), **Signing Secret**, and **Slack Member ID** (`U...`). Both secrets are stored Fernet-encrypted.
3. Copy the **Interactivity Request URL** and **Event Subscriptions Request URL** shown in Settings into your Slack app.
4. In Slack DM with Quillwork:
   - Click **Approve**, **Regenerate**, **Rewrite with feedback**, or **Skip** on scheduled drafts.
   - Send any message to queue an idea for upcoming slots.
   - Send `draft <idea>` to write a draft immediately for your next free slot.
   - Send `ideas` to list queued ideas, or `help` for commands.
   - Reply inside a draft's thread to regenerate that draft with your reply as feedback.
