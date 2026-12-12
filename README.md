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
FRONTEND_ORIGINS=http://localhost:5173,http://localhost:5174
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

## Run the combined Docker app

The EC2 Compose build uses the authenticated frontend in the sibling `frontend` directory and the API in `backend`. Keep both directories beside each other. From `backend`:

```sh
docker compose --env-file .env.ec2 -f compose.ec2.yaml up -d --build
```

The frontend is built to use the same origin as the API. For local testing, open `http://127.0.0.1:8000`; on EC2, put a TLS reverse proxy in front of the app before allowing public access.

## Persisted API data

- `POST /signup` accepts `{ "name": "...", "email": "...", "password": "..." }` and creates an account. Passwords are stored as salted PBKDF2 hashes.
- `POST /login` accepts `{ "email": "...", "password": "..." }` and returns `access_token`, `token_type`, `expires_at`, and a user profile. The server stores only a hash of the revocable session token; sessions expire after seven days.
- `POST /logout` revokes the current bearer session. `GET /me` returns the authenticated user profile.
- `POST /chat` requires an `Authorization: Bearer <token>` header and accepts `{ "question": "...", "conversation_id": "optional UUID" }`. Conversations are associated with the authenticated user.
- `GET /conversations` lists only the authenticated user's conversations. `GET /conversations/{conversation_id}` restores messages only when the conversation belongs to that user.
- `POST /signup` creates a user account; `POST /login` returns a bearer token; `POST /logout` revokes the current token. Send the token as `Authorization: Bearer <token>` to authenticated endpoints.
- `POST /chat` requires authentication, accepts `{ "question": "...", "conversation_id": "optional UUID" }`, persists user and assistant messages, and returns the conversation ID, answer, and source citations. Each conversation is associated with its authenticated user.
- `GET /conversations` lists only the authenticated user's conversations. `GET /conversations/{conversation_id}` restores messages only when the conversation belongs to that user.
- If a customer explicitly asks to raise an issue or ticket in chat, the assistant asks for its description; the next message creates a support ticket and returns its ticket number in the chat response. The pending intake state is stored in the `ticket_intakes` table.
- `POST /tickets`, `GET /tickets`, and `PATCH /tickets/{ticket_id}` create/list tickets and update their status.
- `POST /payments`, `GET /payments`, and `PATCH /payments/{payment_id}` create/list payment status records and update a status.

The React app stores its access token and non-secret user profile in local storage; it does not store the submitted password. Conversation IDs are stored separately per user. Use HTTPS in deployment to protect bearer tokens in transit.
The React app stores its bearer token and the active conversation ID per user in local storage. Conversations created before ownership was added have no owner and are intentionally excluded from authenticated conversation history.

## Prototype security boundary

Chat and conversation history require authentication and enforce conversation ownership. Ticket and payment routes are still not scoped to authenticated users, and payment status can still be changed through API routes. Do not use real customer/payment data or expose the prototype publicly until those routes have ownership checks, rate limits, HTTPS, and trusted payment-provider webhook verification. Payment status must be updated by a trusted server integration in production, not accepted from an arbitrary browser.
Conversation and chat endpoints require backend-verified bearer sessions and enforce conversation ownership. Ticket and payment endpoints are still unauthenticated and expose shared records; do not expose this prototype publicly or use real customer/payment data until those endpoints have authentication and ownership checks, rate limits are added, HTTPS is enabled, and payment updates are restricted to a trusted server integration. For production, prefer an HttpOnly secure cookie or an identity provider such as Cognito over storing bearer tokens in browser local storage.
