"""FastAPI routes for RAG chat, support tickets, and payment status records."""

from __future__ import annotations

import logging
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID, uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from auth import CurrentSession, CurrentUser, hash_password, issue_session, verify_password
from database import Base, engine, get_db
from models import (
    ChatMessage,
    Conversation,
    ConversationOwnership,
    PaymentStatus,
    SupportTicket,
    TicketIntake,
    User,
)
from service import (
    ask_for_issue_description,
    get_answer,
    is_ticket_cancellation,
    is_ticket_request,
)

load_dotenv()
logger = logging.getLogger(__name__)
PASSWORD_ITERATIONS = 600_000
SESSION_LIFETIME = timedelta(days=7)
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # create_all is suitable for the first prototype; use Alembic migrations later.
    Base.metadata.create_all(bind=engine)
    conversation_columns = {
        column["name"] for column in inspect(engine).get_columns("conversations")
    }
    if "user_id" not in conversation_columns:
        with engine.begin() as connection:
            connection.execute(text(
                "ALTER TABLE conversations ADD COLUMN user_id VARCHAR(36) "
                "REFERENCES users(id) ON DELETE CASCADE"
            ))
            connection.execute(text(
                "CREATE INDEX IF NOT EXISTS ix_conversations_user_id "
                "ON conversations (user_id)"
            ))
    yield


app = FastAPI(title="Insurance RAG Chat API", version="1.0.0", lifespan=lifespan)
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5173,http://localhost:5174",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Name must not be empty.")
        return normalized

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().casefold()
        if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized) is None:
            raise ValueError("Enter a valid email address.")
        return normalized


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().casefold()
        if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized) is None:
            raise ValueError("Enter a valid email address.")
        return normalized


class UserResponse(BaseModel):
    id: UUID
    name: str
    email: str
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserResponse


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: UUID | None = None



class ChatResponse(BaseModel):
    conversation_id: UUID
    answer: str
    sources: list[dict] = Field(default_factory=list)
    ticket_number: str | None = None


class ChatMessageResponse(BaseModel):
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    sources: list[dict] = Field(default_factory=list)
    created_at: datetime


class ConversationResponse(BaseModel):
    id: UUID
    title: str
    messages: list[ChatMessageResponse]
    created_at: datetime
    updated_at: datetime


class ConversationSummary(BaseModel):
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class TicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    category: str = Field(min_length=2, max_length=80)
    details: str = Field(min_length=3, max_length=5000)
    conversation_id: UUID | None = None


class TicketStatusUpdate(BaseModel):
    status: Literal["open", "in_progress", "resolved", "closed"]


class TicketResponse(BaseModel):
    id: UUID
    ticket_number: str
    conversation_id: UUID | None
    subject: str
    category: str
    details: str
    status: str
    created_at: datetime
    updated_at: datetime


PaymentState = Literal["pending", "processing", "paid", "failed", "refunded", "cancelled"]


class PaymentCreate(BaseModel):
    payment_reference: str = Field(min_length=1, max_length=120)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    status: PaymentState = "pending"
    note: str | None = Field(default=None, max_length=2000)


class PaymentUpdate(BaseModel):
    status: PaymentState
    note: str | None = Field(default=None, max_length=2000)


class PaymentResponse(BaseModel):
    id: UUID
    payment_reference: str
    amount: Decimal | None
    currency: str
    status: str
    note: str | None
    updated_at: datetime

DbSession = Annotated[Session, Depends(get_db)]


def _normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if not EMAIL_PATTERN.fullmatch(normalized):
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    return normalized


def _hash_password(password: str, salt: bytes | None = None) -> str:
    password_salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), password_salt, PASSWORD_ITERATIONS
    )
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${password_salt.hex()}${digest.hex()}"


def _verify_password(password: str, encoded_hash: str) -> bool:
    try:
        algorithm, iterations, salt_hex, expected_hex = encoded_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        actual = _hash_password(password, bytes.fromhex(salt_hex)).split("$")[-1]
        return int(iterations) == PASSWORD_ITERATIONS and hmac.compare_digest(actual, expected_hex)
    except (ValueError, TypeError):
        return False


def _new_session(db: Session, user: User) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + SESSION_LIFETIME
    db.add(LoginSession(
        user_id=user.id,
        token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        expires_at=expires_at,
    ))
    return token, expires_at


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    db: DbSession,
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise _unauthorized()
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise _unauthorized()

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    login_session = db.scalar(
        select(LoginSession).where(LoginSession.token_hash == token_hash)
    )
    if login_session is None:
        raise _unauthorized()
    expires_at = login_session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        raise _unauthorized()
    return login_session.user


CurrentUser = Annotated[User, Depends(get_current_user)]


def _ticket_response(ticket: SupportTicket) -> TicketResponse:
    return TicketResponse(
        id=UUID(ticket.id),
        ticket_number=ticket.ticket_number,
        conversation_id=UUID(ticket.conversation_id) if ticket.conversation_id else None,
        subject=ticket.subject,
        category=ticket.category,
        details=ticket.details,
        status=ticket.status,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at
    )


def _payment_response(payment: PaymentStatus) -> PaymentResponse:
    return PaymentResponse(
        id=UUID(payment.id),
        payment_reference=payment.payment_reference,
        amount=payment.amount,
        currency=payment.currency,
        status=payment.status,
        note=payment.note,
        updated_at=payment.updated_at,
    )


def _user_response(user: User) -> UserResponse:
    return UserResponse(
        id=UUID(user.id),
        name=user.name,
        email=user.email,
        created_at=user.created_at,
    )


def _get_owned_conversation(
    db: Session,
    conversation_id: str,
    user_id: str,
) -> Conversation | None:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        return None
    ownership = db.get(ConversationOwnership, conversation_id)
    if ownership is None or ownership.user_id != user_id:
        return None
    return conversation


@app.post("/signup", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: DbSession) -> UserResponse:
    user = User(
        name=payload.name,
        email=payload.email,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account already exists for this email.") from exc
    db.refresh(user)
    return _user_response(user)


@app.post("/login", response_model=AuthTokenResponse)
def login(payload: LoginRequest, db: DbSession) -> AuthTokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token, expires_at = issue_session(db, user.id)
    return AuthTokenResponse(
        access_token=token,
        expires_at=expires_at,
        user=_user_response(user),
    )


@app.get("/me", response_model=UserResponse)
def get_me(current_user: CurrentUser) -> UserResponse:
    return _user_response(current_user)


@app.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(user_session: CurrentSession, db: DbSession) -> Response:
    db.delete(user_session)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/health")
def health(db: DbSession) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.exception("Database health check failed")
        raise HTTPException(status_code=503, detail="Database is unavailable") from exc
    return {"status": "ok", "database": "connected"}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest, db: DbSession, current_user: CurrentUser) -> ChatResponse:
    requested_id = str(request.conversation_id) if request.conversation_id else None
    conversation = (
        _get_owned_conversation(db, requested_id, current_user.id)
        if requested_id
        else None
    )
    if requested_id and conversation is None and db.get(Conversation, requested_id) is not None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if conversation is None:
        conversation = Conversation(
            id=requested_id or str(uuid4()),
            user_id=user.id,
            title=request.question.strip()[:200] or "New conversation",
        )
        db.add(conversation)
        db.flush()
        db.add(ConversationOwnership(
            conversation_id=conversation.id,
            user_id=current_user.id,
        ))
        db.commit()
        db.refresh(conversation)

    db.add(ChatMessage(
        conversation_id=conversation.id,
        role="user",
        content=request.question.strip(),
        sources=[],
    ))
    db.commit()

    try:
        ticket_number = None
        sources = []
        pending_intake = db.get(TicketIntake, conversation.id)
        if pending_intake is not None:
            if is_ticket_cancellation(request.question):
                db.delete(pending_intake)
                answer = "Okay, I canceled the support ticket request."
            else:
                details = request.question.strip()
                subject = details.splitlines()[0][:200].strip()
                ticket = SupportTicket(
                    conversation_id=conversation.id,
                    subject=subject if len(subject) >= 3 else "Support request",
                    category="Other",
                    details=details,
                    status="open",
                )
                db.add(ticket)
                db.flush()
                ticket_number = ticket.ticket_number
                db.delete(pending_intake)
                answer = (
                    f"I've created your support ticket {ticket_number}. "
                    "Our support team can review the issue details you shared."
                )
        elif is_ticket_request(request.question):
            answer = ask_for_issue_description()
            db.add(TicketIntake(conversation_id=conversation.id))
        else:
            rag_result = get_answer(request.question)
            answer = str(rag_result.get("answer", ""))
            sources = rag_result.get("sources", [])
    except Exception as exc:
        logger.exception("Chat request failed for conversation %s", conversation.id)
        raise HTTPException(
            status_code=502,
            detail="The assistant could not process your message. Your message was saved; please retry.",
        ) from exc

    db.add(ChatMessage(
        conversation_id=conversation.id,
        role="assistant",
        content=answer,
        sources=sources,
    ))
    conversation.updated_at = datetime.now().astimezone()
    db.commit()
    return ChatResponse(
        conversation_id=UUID(conversation.id),
        answer=answer,
        sources=sources,
        ticket_number=ticket_number,
    )


@app.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(
    db: DbSession,
    current_user: CurrentUser,
) -> list[ConversationSummary]:
    statement = (
        select(Conversation)
        .join(
            ConversationOwnership,
            ConversationOwnership.conversation_id == Conversation.id,
        )
        .where(ConversationOwnership.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
    )
    return [
        ConversationSummary(
            id=UUID(conversation.id),
            title=conversation.title,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
        )
        for conversation in db.scalars(statement)
    ]


@app.get("/conversations/{conversation_id}", response_model=ConversationResponse)
def get_conversation(
    conversation_id: UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> ConversationResponse:
    conversation = _get_owned_conversation(db, str(conversation_id), current_user.id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ConversationResponse(
        id=UUID(conversation.id),
        title=conversation.title,
        messages=[
            ChatMessageResponse(
                id=UUID(message.id),
                role=message.role,
                content=message.content,
                sources=message.sources or [],
                created_at=message.created_at,
            )
            for message in conversation.messages
        ],
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


@app.post("/tickets", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def create_ticket(payload: TicketCreate, db: DbSession) -> TicketResponse:
    conversation_id = str(payload.conversation_id) if payload.conversation_id else None
    if conversation_id and db.get(Conversation, conversation_id) is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    ticket = SupportTicket(
        conversation_id=conversation_id,
        subject=payload.subject.strip(),
        category=payload.category.strip(),
        details=payload.details.strip(),
        status="open",
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return _ticket_response(ticket)


@app.get("/tickets", response_model=list[TicketResponse])
def list_tickets(
    db: DbSession,
    ticket_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[TicketResponse]:
    statement = select(SupportTicket).order_by(SupportTicket.created_at.desc()).limit(limit)
    if ticket_status:
        statement = statement.where(SupportTicket.status == ticket_status)
    return [_ticket_response(ticket) for ticket in db.scalars(statement)]


@app.patch("/tickets/{ticket_id}", response_model=TicketResponse)
def update_ticket(ticket_id: UUID, payload: TicketStatusUpdate, db: DbSession) -> TicketResponse:
    ticket = db.get(SupportTicket, str(ticket_id))
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    ticket.status = payload.status
    db.commit()
    db.refresh(ticket)
    return _ticket_response(ticket)


@app.post("/payments", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED)
def create_payment(payload: PaymentCreate, db: DbSession) -> PaymentResponse:
    payment = PaymentStatus(
        payment_reference=payload.payment_reference.strip(),
        amount=payload.amount,
        currency=payload.currency.upper(),
        status=payload.status,
        note=payload.note,
    )
    db.add(payment)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Payment reference already exists") from exc
    db.refresh(payment)
    return _payment_response(payment)


@app.get("/payments", response_model=list[PaymentResponse])
def list_payments(
    db: DbSession,
    payment_status: PaymentState | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[PaymentResponse]:
    statement = select(PaymentStatus).order_by(PaymentStatus.updated_at.desc()).limit(limit)
    if payment_status:
        statement = statement.where(PaymentStatus.status == payment_status)
    return [_payment_response(payment) for payment in db.scalars(statement)]


@app.patch("/payments/{payment_id}", response_model=PaymentResponse)
def update_payment(payment_id: UUID, payload: PaymentUpdate, db: DbSession) -> PaymentResponse:
    payment = db.get(PaymentStatus, str(payment_id))
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    payment.status = payload.status
    if payload.note is not None:
        payment.note = payload.note
    db.commit()
    db.refresh(payment)
    return _payment_response(payment)