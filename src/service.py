"""Application services shared by FastAPI routes."""

from typing import Any

from RAG.rag_service import get_answer as _get_rag_answer


def get_answer(question: str) -> dict[str, Any]:
    """Run the hybrid retriever and grounded LLM answer generation."""
    return _get_rag_answer(question)