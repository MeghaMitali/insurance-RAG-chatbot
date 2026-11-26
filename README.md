# Insurance RAG backend (local prototype)

## Start PostgreSQL

From the `backend` directory, start the local PostgreSQL service with Docker Compose:

```sh
docker compose up -d postgres
```

The local database is `insurance_rag` on `localhost:5432`. The default Compose password is for local development only. Set `POSTGRES_PASSWORD` before starting Compose if you choose a different password, and use the matching password in `src/.env`.

## Configure environment

Keep the existing `OPENAI_API_KEY` in `src/.env` and add/update these non-secret settings:

```dotenv
DATABASE_URL=postgresql+psycopg://postgres:local_dev_password@localhost:5432/insurance_rag
FRONTEND_ORIGINS=http://localhost:5173
```

`src/.env.example` is a template. Never commit `src/.env` or paste API keys into source control or chat.

## Install and start the API

From the `backend` directory:

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd src
uvicorn main:app --reload
```

The first request loads and indexes the PDFs under `backend/documents`; this can take a little while. Tables are created automatically when the API starts. This `create_all` setup is for the prototype; introduce Alembic migrations before making schema changes in a deployed database.

The API docs are available at `http://localhost:8000/docs`; `GET /health` checks the database connection.

## Frontend

From the `frontend` directory, run `npm run dev`. The React app calls `http://localhost:8000` by default. To use a different API origin, define `VITE_API_BASE_URL` in the frontend environment.

## Persisted API data

- `POST /chat` accepts `{ "question": "...", "conversation_id": "optional UUID" }`, runs the hybrid RAG retriever and LLM, persists user and assistant messages, and returns the conversation ID, answer, and source citations.
- `GET /conversations/{conversation_id}` restores saved messages and citations.
- `POST /tickets`, `GET /tickets`, and `PATCH /tickets/{ticket_id}` create/list tickets and update their status.
- `POST /payments`, `GET /payments`, and `PATCH /payments/{payment_id}` create/list payment status records and update a status.

The React chat stores its conversation ID in local storage and sends it with later turns. Ticket submissions and the overview payment status read the FastAPI endpoints.

## Prototype security boundary

These routes currently have no user authentication or authorization. Anyone who can reach the API can read/update all tickets and payment statuses and can request chat responses. Do not expose this prototype to the public internet or use real customer/payment data until authentication, ownership checks, rate limits, HTTPS, and trusted payment-provider webhook verification are implemented. Payment status must be updated by a trusted server integration in production, not accepted from an arbitrary browser.
