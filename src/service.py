"""Application services shared by FastAPI routes."""

import re
from typing import Any, Literal

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate

from RAG.rag_service import get_answer as _get_rag_answer

IntentRoute = Literal["DIRECT", "RETRIEVE", "TICKET_LOOKUP", "CLARIFY"]

_TICKET_REQUEST = re.compile(
    r"\b(?:raise|create|open|submit|file|log)\s+(?:(?:a|an)\s+)?(?:support\s+)?"
    r"(?:issue|ticket|complaint|problem)\b",
    re.IGNORECASE,
)
_TICKET_NUMBER = re.compile(r"\bTCK-[A-Z0-9]{8}\b", re.IGNORECASE)
_TICKET_STATUS_INTENT = re.compile(
    r"\b(?:status|state|track|tracking|progress|update|where)\b",
    re.IGNORECASE,
)
_TICKET_REFERENCE = re.compile(r"\b(?:ticket|tck|support request)\b", re.IGNORECASE)
_SOCIAL_ONLY = re.compile(
    r"^\s*(?:good job|nice work|great work|thanks(?: so much| a lot)?|thank you|"
    r"great|awesome|perfect)\s*[!.?]*\s*$",
    re.IGNORECASE,
)
_GENERAL_DEFINITION = re.compile(
    r"^\s*(?:what(?:\s+is|'s)\s+(?:an?\s+)?|define\s+|explain\s+)"
    r"(?:insurance\s+)?(?:deductible|premium|claim|copay|co-pay|coinsurance|"
    r"no-claim bonus|insurance)\b"
    r"(?:\s+(?:mean|means|in general))?\s*[?.!]*\s*$",
    re.IGNORECASE,
)
_POLICY_CONTEXT = re.compile(
    r"\b(?:my|mine|our|policy|coverage|covered|claim|refund|reimburse(?:ment)?|"
    r"payout|premium|deductible|renewal|cancellation|exclusion|endorsement|"
    r"own damage|policy schedule|sum insured|waiting period|cashless|"
    r"motor|auto|automobile|vehicle|car|home|property|health|life|travel|"
    r"bank account|cubre|cubierto|cobertura|póliza|seguro)\b",
    re.IGNORECASE,
)
_AMBIGUOUS_AMOUNT = re.compile(
    r"\bhow much\b.{0,80}\b(?:pay|cost|owe|spend)\b",
    re.IGNORECASE,
)
_PERSONAL_REFERENCE = re.compile(r"\b(?:my|mine|our|ours|me|i)\b", re.IGNORECASE)
_CLAIM_OR_PAYMENT = re.compile(
    r"\b(?:claim|payment|refund|transaction|reimbursement|payout)\b",
    re.IGNORECASE,
)
_RECORD_STATUS_INTENT = re.compile(
    r"\b(?:status|approved|denied|rejected|settled|pending|processing|received|"
    r"delayed|overdue|where|when|check|track|follow[\s-]?up|details|record)\b",
    re.IGNORECASE,
)
_PERSONAL_PAYOUT = re.compile(r"\b(?:get|been)\s+paid\b", re.IGNORECASE)
_PERSONAL_COVERAGE_QUESTION = re.compile(
    r"\b(?:am i|do i|does my|is my|will i|will my|can i)\b"
    r".{0,160}\b(?:covered|coverage|cover|eligible)\b",
    re.IGNORECASE | re.DOTALL,
)
_POLICY_TYPE = re.compile(
    r"\b(?:auto|automobile|motor|car|vehicle|home|house|property|health|medical|"
    r"life|travel|renters|tenant)\b",
    re.IGNORECASE,
)
_DAMAGE_EVENT = re.compile(
    r"\b(?:fire|theft|collision|crash|accident|flood|water|storm|hail|vandalism|"
    r"glass|impact|earthquake|lightning|wind|burst pipe|short circuit)\b",
    re.IGNORECASE,
)


def get_answer(question: str) -> dict[str, Any]:
    """Run the hybrid retriever and grounded LLM answer generation."""
    return _get_rag_answer(question)


def is_social_message(question: str) -> bool:
    """Return whether a message is only a brief social acknowledgment."""
    return _SOCIAL_ONLY.fullmatch(question) is not None


def route_intent(question: str) -> IntentRoute:
    """Choose whether a message needs a direct answer, policy retrieval, or clarification."""
    if is_ticket_status_request(question):
        return "TICKET_LOOKUP"
    if (
        is_underspecified_personal_coverage_question(question)
        or is_personal_claim_or_payment_status_request(question)
    ):
        return "CLARIFY"
    if _AMBIGUOUS_AMOUNT.search(question) and not _POLICY_CONTEXT.search(question):
        return "CLARIFY"
    if is_social_message(question) or _GENERAL_DEFINITION.fullmatch(question):
        return "DIRECT"
    if _POLICY_CONTEXT.search(question):
        return "RETRIEVE"
    return "DIRECT"


def is_ticket_request(question: str) -> bool:
    """Return whether the customer explicitly asked to create a support ticket."""
    return _TICKET_REQUEST.search(question) is not None


def is_ticket_status_request(question: str) -> bool:
    """Return whether the customer is asking about an existing support ticket."""
    has_status_intent = _TICKET_STATUS_INTENT.search(question) is not None
    has_ticket_reference = (
        _TICKET_REFERENCE.search(question) is not None
        or _TICKET_NUMBER.search(question) is not None
    )
    return has_status_intent and has_ticket_reference


def extract_ticket_number(question: str) -> str | None:
    """Extract a ticket number from a customer message, if present."""
    match = _TICKET_NUMBER.search(question)
    return match.group().upper() if match is not None else None


def answer_general_question(question: str) -> str:
    """Answer general questions without asserting company-specific policy facts."""
    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "Answer general knowledge questions clearly and concisely. You are not an insurer: "
            "do not invent company-specific policy terms, personal coverage, account details, "
            "or claim/payment status. If the question asks about a specific insurance product "
            "or company process, say that the policy documents or support team must confirm it.",
        ),
        ("human", "{question}"),
    ])
    llm = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0,
        timeout=30,
        max_retries=0,
    )
    response = (prompt | llm).invoke({"question": question.strip()})
    if not isinstance(response.content, str) or not response.content.strip():
        raise ValueError("The assistant returned an empty direct answer.")
    return response.content.strip()


def is_ticket_cancellation(question: str) -> bool:
    """Return whether the customer canceled the pending ticket intake."""
    normalized = question.strip().casefold().strip(" .!?")
    return normalized in {
        "cancel",
        "cancel ticket",
        "never mind",
        "nevermind",
        "stop",
        "no",
        "no thanks",
        "do not submit",
        "don't submit",
    }


def is_ticket_confirmation(question: str) -> bool:
    """Return whether the customer explicitly confirmed ticket submission."""
    normalized = question.strip().casefold().strip(" .!?")
    return normalized in {
        "yes",
        "yes, submit",
        "yes, please submit",
        "confirm",
        "i confirm",
        "confirm ticket",
        "submit",
        "submit ticket",
        "create ticket",
    }


def is_personal_claim_or_payment_status_request(question: str) -> bool:
    """Identify personal record lookups that this app cannot perform safely."""
    has_personal_reference = _PERSONAL_REFERENCE.search(question) is not None
    has_record = _CLAIM_OR_PAYMENT.search(question) is not None
    has_status_intent = _RECORD_STATUS_INTENT.search(question) is not None
    return (
        has_personal_reference
        and has_status_intent
        and (has_record or _PERSONAL_PAYOUT.search(question) is not None)
    )


def is_underspecified_personal_coverage_question(question: str) -> bool:
    """Require the policy type and damage event before searching general policy text."""
    if _PERSONAL_COVERAGE_QUESTION.search(question) is None:
        return False
    return (
        _POLICY_TYPE.search(question) is None
        or _DAMAGE_EVENT.search(question) is None
    )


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
