"""Application services shared by FastAPI routes."""

import re
from typing import Any

from langchain_openai import ChatOpenAI

from RAG.rag_service import get_answer as _get_rag_answer

_TICKET_REQUEST = re.compile(
    r"\b(?:raise|create|open|submit|file|log)\s+(?:(?:a|an)\s+)?(?:support\s+)?"
    r"(?:issue|ticket|complaint|problem)\b",
    re.IGNORECASE,
)


def get_answer(question: str) -> dict[str, Any]:
    """Run the hybrid retriever and grounded LLM answer generation."""
    return _get_rag_answer(question)


def is_ticket_request(question: str) -> bool:
    """Return whether the customer explicitly asked to create a support ticket."""
    return _TICKET_REQUEST.search(question) is not None


def is_ticket_cancellation(question: str) -> bool:
    """Return whether the customer canceled the pending ticket intake."""
    normalized = question.strip().casefold().strip(" .!?")
    return normalized in {"cancel", "cancel ticket", "never mind", "nevermind", "stop"}


def ask_for_issue_description() -> str:
    """Ask the customer for issue details before creating their ticket."""
    response = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0,
        timeout=30,
        max_retries=0,
    ).invoke(
        "A customer wants to raise a support ticket but has not described the issue. "
        "Ask them in one concise, friendly sentence to describe what happened and include "
        "helpful details such as relevant dates or claim/policy references if available. "
        "Do not ask for payment card details and do not say a ticket has already been created."
    )
    if not isinstance(response.content, str) or not response.content.strip():
        raise ValueError("The assistant returned an empty ticket-intake prompt.")
    return response.content.strip()
