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

When running the Vite frontend at `http://localhost:5173` against this Compose API, allow that origin and recreate the app:

```sh
FRONTEND_ORIGINS=http://localhost:5173 docker compose --env-file .env.ec2 -f compose.ec2.yaml up -d --force-recreate app
```

## Evaluate RAG answers with LangSmith

Set `LANGSMITH_API_KEY` and `RAG_TARGET=RAG.rag_service:get_answer` in `src/.env`. The target returns the generated answer, retrieved contexts and filenames, and an `ANSWER` or `ABSTAIN` status. From the backend directory, create the dataset once and run the evaluation:

```sh
PYTHONPATH=src .venv/bin/python -m evaluators.create_dataset
PYTHONPATH=src .venv/bin/python -m evaluators.run_evaluators
```

## Persisted API data

- `POST /signup` accepts `{ "name": "...", "email": "...", "password": "..." }` and creates an account. Passwords are stored as salted PBKDF2 hashes.
- `POST /login` accepts `{ "email": "...", "password": "..." }` and returns `access_token`, `token_type`, `expires_at`, and a user profile. The server stores only a hash of the revocable session token; sessions expire after seven days.
- `POST /logout` revokes the current bearer session. `GET /me` returns the authenticated user profile.
- `POST /chat` requires an `Authorization: Bearer <token>` header and accepts `{ "question": "...", "conversation_id": "optional UUID" }`. Conversations are associated with the authenticated user.
- `GET /conversations` lists only the authenticated user's conversations. `GET /conversations/{conversation_id}` restores messages only when the conversation belongs to that user.
- `POST /signup` creates a user account; `POST /login` returns a bearer token; `POST /logout` revokes the current token. Send the token as `Authorization: Bearer <token>` to authenticated endpoints.
- `POST /chat` requires authentication, accepts `{ "question": "...", "conversation_id": "optional UUID" }`, persists user and assistant messages, and returns the conversation ID, answer, and source citations. Each conversation is associated with its authenticated user.
- Chat routes short acknowledgments and general knowledge questions directly, company-policy questions to document retrieval, ticket-status questions to an authenticated database lookup, and underspecified requests to clarification.
- `GET /conversations` lists only the authenticated user's conversations. `GET /conversations/{conversation_id}` restores messages only when the conversation belongs to that user.
- If a customer explicitly asks to raise an issue or ticket in chat, the assistant asks for its description and then requires a separate `confirm` before creating the ticket. `cancel` discards the pending request. Intake and confirmation state are stored in the `ticket_intakes` and `ticket_confirmations` tables.
- Chat can look up a support ticket's status by its `TCK-...` number for the authenticated user, or use the latest ticket in the current conversation when no number is given.
- Chat does not read customer-specific claim or payment records. It abstains on personal status lookups because the current record schema has no per-user ownership; general policy questions can still use the shared PDF corpus.
- `POST /tickets`, `GET /tickets`, and `PATCH /tickets/{ticket_id}` create/list tickets and update their status.
- `POST /payments`, `GET /payments`, and `PATCH /payments/{payment_id}` create/list payment status records and update a status.

The React app stores its access token and non-secret user profile in local storage; it does not store the submitted password. Conversation IDs are stored separately per user. Use HTTPS in deployment to protect bearer tokens in transit.
The React app stores its bearer token and the active conversation ID per user in local storage. Conversations created before ownership was added have no owner and are intentionally excluded from authenticated conversation history.

## Chat corpus and tracing scope

Every PDF under `backend/documents` is treated as part of one shared public reference corpus available to all authenticated chat users. Do not place customer-specific or access-restricted documents there; the current PDFs have no per-document ownership, policy-version, or effective-date metadata. If documents provide `policy_version`, `effective_from`, or `effective_to` metadata, the retriever filters explicitly requested versions/dates and excludes entries whose required metadata is missing or invalid. The answer service also excludes retrieved chunks unless their server-assigned access scope is `public`.

Chat model calls follow `LANGSMITH_TRACING`; Compose defaults it to `false`. When enabled, LangChain model calls are sent to the configured LangSmith project and can include questions, retrieved passages, and answers. Use synthetic data for local trace checks and enable tracing in production only after approving that data flow. Custom retrieval code is not emitted as separate spans unless instrumented. The evaluation scripts also submit their dataset examples, retrieved contexts, and model outputs to LangSmith.

## Prototype security boundary

Chat and conversation history require authentication and enforce conversation ownership. Ticket and payment routes are still not scoped to authenticated users, and payment status can still be changed through API routes. Do not use real customer/payment data or expose the prototype publicly until those routes have ownership checks, rate limits, HTTPS, and trusted payment-provider webhook verification. Payment status must be updated by a trusted server integration in production, not accepted from an arbitrary browser.
Conversation and chat endpoints require backend-verified bearer sessions and enforce conversation ownership. Ticket and payment endpoints are still unauthenticated and expose shared records; do not expose this prototype publicly or use real customer/payment data until those endpoints have authentication and ownership checks, rate limits are added, HTTPS is enabled, and payment updates are restricted to a trusted server integration. For production, prefer an HttpOnly secure cookie or an identity provider such as Cognito over storing bearer tokens in browser local storage.
