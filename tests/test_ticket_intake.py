from __future__ import annotations

import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

import main
from fastapi import HTTPException

from models import (
    ChatMessage,
    Conversation,
    ConversationOwnership,
    SupportTicket,
    TicketConfirmation,
    TicketIntake,
    User,
)


class FakeSession:
    def __init__(self) -> None:
        self.conversation = Conversation(id=str(uuid4()), title="Test conversation")
        self.conversations = {self.conversation.id: self.conversation}
        self.user = User(
            id=str(uuid4()),
            name="Test User",
            email="test@example.com",
            password_hash="unused",
        )
        self.ownership = ConversationOwnership(
            conversation_id=self.conversation.id,
            user_id=self.user.id,
        )
        self.ownerships = {self.conversation.id: self.ownership}
        self.pending_intake: TicketIntake | None = None
        self.pending_confirmation: TicketConfirmation | None = None
        self.ticket: SupportTicket | None = None
        self.messages: list[ChatMessage] = []
        self.refreshed: object | None = None

    def get(self, model: type, key: str) -> object | None:
        if model is Conversation:
            return self.conversations.get(key)
        if model is ConversationOwnership:
            return self.ownerships.get(key)
        if model is TicketConfirmation and self.pending_confirmation is not None:
            return self.pending_confirmation
        if model is TicketIntake and self.pending_intake is not None:
            return self.pending_intake
        return None

    def add(self, instance: object) -> None:
        if isinstance(instance, Conversation):
            self.conversations[instance.id] = instance
        elif isinstance(instance, ConversationOwnership):
            self.ownerships[instance.conversation_id] = instance
        elif isinstance(instance, TicketIntake):
            self.pending_intake = instance
        elif isinstance(instance, TicketConfirmation):
            self.pending_confirmation = instance
        elif isinstance(instance, SupportTicket):
            self.ticket = instance
        elif isinstance(instance, ChatMessage):
            self.messages.append(instance)

    def delete(self, instance: object) -> None:
        if instance is self.pending_intake:
            self.pending_intake = None
        if instance is self.pending_confirmation:
            self.pending_confirmation = None

    def flush(self) -> None:
        if self.ticket is not None:
            self.ticket.id = self.ticket.id or str(uuid4())
            self.ticket.ticket_number = (
                self.ticket.ticket_number or f"TCK-{uuid4().hex[:8].upper()}"
            )

    def commit(self) -> None:
        pass

    def refresh(self, instance: object) -> None:
        self.refreshed = instance

class TicketIntakeTests(unittest.TestCase):
    def test_description_creates_ticket_and_returns_number_in_chat(self) -> None:
        db = FakeSession()
        conversation_id = UUID(db.conversation.id)
        with patch.object(
            main, "ask_for_issue_description", return_value="Please describe the issue."
        ), patch.object(
            main, "get_answer", side_effect=AssertionError("RAG should not run")
        ):
            prompt = main.chat(
                main.ChatRequest(
                    question="I want to raise an issue",
                    conversation_id=conversation_id,
                ),
                db,
                db.user,
            )
            response = main.chat(
                main.ChatRequest(
                    question="My claim has been delayed for two weeks",
                    conversation_id=conversation_id,
                ),
                db,
                db.user,
            )
            self.assertIsNone(db.ticket)
            self.assertEqual(
                db.pending_confirmation.details,
                "My claim has been delayed for two weeks",
            )
            self.assertIn("Reply 'confirm'", response.answer)
            self.assertIsNone(response.ticket_number)
            created = main.chat(
                main.ChatRequest(
                    question="confirm",
                    conversation_id=conversation_id,
                ),
                db,
                db.user,
            )

        self.assertEqual(prompt.answer, "Please describe the issue.")
        self.assertIsNone(prompt.ticket_number)
        self.assertIsNotNone(db.ticket)
        self.assertIsNone(db.pending_intake)
        self.assertIsNone(db.pending_confirmation)
        self.assertEqual(db.ticket.details, "My claim has been delayed for two weeks")
        self.assertEqual(created.ticket_number, db.ticket.ticket_number)
        self.assertIn(db.ticket.ticket_number, created.answer)
        self.assertEqual(db.messages[-1].content, created.answer)

    def test_cancellation_after_details_does_not_create_ticket(self) -> None:
        db = FakeSession()
        conversation_id = UUID(db.conversation.id)
        with patch.object(
            main, "ask_for_issue_description", return_value="Please describe the issue."
        ):
            main.chat(
                main.ChatRequest(
                    question="I want to raise an issue",
                    conversation_id=conversation_id,
                ),
                db,
                db.user,
            )
            main.chat(
                main.ChatRequest(
                    question="My claim was delayed",
                    conversation_id=conversation_id,
                ),
                db,
                db.user,
            )
            canceled = main.chat(
                main.ChatRequest(
                    question="cancel",
                    conversation_id=conversation_id,
                ),
                db,
                db.user,
            )

        self.assertIsNone(db.ticket)
        self.assertIsNone(db.pending_intake)
        self.assertIsNone(db.pending_confirmation)
        self.assertIn("canceled", canceled.answer)

    def test_new_conversation_is_owned_by_authenticated_user(self) -> None:
        db = FakeSession()
        with patch.object(
            main,
            "get_answer",
            return_value={
                "answer": "I couldn't find supporting passages.",
                "sources": [],
                "status": "ABSTAIN",
            },
        ):
            response = main.chat(
                main.ChatRequest(question="What does my policy cover?"),
                db,
                db.user,
            )

        ownership = db.ownerships[str(response.conversation_id)]
        self.assertEqual(ownership.user_id, db.user.id)

    def test_user_cannot_read_another_users_conversation(self) -> None:
        db = FakeSession()
        other_user = User(
            id=str(uuid4()),
            name="Other User",
            email="other@example.com",
            password_hash="unused",
        )

        with self.assertRaises(HTTPException) as raised:
            main.get_conversation(UUID(db.conversation.id), db, other_user)

        self.assertEqual(raised.exception.status_code, 404)

    def test_user_cannot_append_to_another_users_conversation(self) -> None:
        db = FakeSession()
        other_user = User(
            id=str(uuid4()),
            name="Other User",
            email="other@example.com",
            password_hash="unused",
        )
        before = len(db.messages)

        with self.assertRaises(HTTPException) as raised:
            main.chat(
                main.ChatRequest(
                    question="Read this conversation",
                    conversation_id=UUID(db.conversation.id),
                ),
                db,
                other_user,
            )

        self.assertEqual(raised.exception.status_code, 404)
        self.assertEqual(len(db.messages), before)


if __name__ == "__main__":
    unittest.main()
