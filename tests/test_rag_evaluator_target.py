import os
import unittest
from unittest.mock import patch

from langchain_core.documents import Document

from RAG import rag_service
from evaluators.target import target


class _FakePrompt:
    def __init__(self, status="ANSWER"):
        self.status = status

    def __or__(self, _):
        return self

    def invoke(self, _):
        return rag_service.GroundedAnswer(
            answer="Fire damage is covered [S1]." if self.status == "ANSWER" else "The excerpts do not establish this.",
            status=self.status,
        )


class RagEvaluatorTargetTests(unittest.TestCase):
    def test_no_retrieved_context_returns_abstention_shape(self):
        with patch.object(rag_service, "hybrid_search", return_value=[]):
            result = rag_service.get_answer("Is an unlisted loss covered?")

        self.assertEqual(result["status"], "ABSTAIN")
        self.assertEqual(result["contexts"], [])
        self.assertEqual(result["source_filenames"], [])
        self.assertEqual(result["sources"], [])

    def test_target_uses_default_rag_pipeline_and_returns_evaluator_fields(self):
        document = Document(
            page_content="The listed vehicle is covered for fire damage.",
            metadata={"source": "/documents/motor.pdf", "page": 0, "access_scope": "public"},
        )
        with (
            patch.dict(os.environ, {"RAG_TARGET": ""}),
            patch.object(rag_service, "hybrid_search", return_value=[document]),
            patch.object(
                rag_service.ChatPromptTemplate,
                "from_messages",
                return_value=_FakePrompt(),
            ),
            patch.object(rag_service, "ChatOpenAI") as chat_model,
        ):
            chat_model.return_value.with_structured_output.return_value = object()
            result = target({"question": "Is fire damage covered?"})

        self.assertEqual(result["status"], "ANSWER")
        self.assertEqual(result["contexts"], [document.page_content])
        self.assertEqual(result["source_filenames"], ["motor.pdf"])
        self.assertEqual(result["answer"], "Fire damage is covered [S1].")

    def test_target_preserves_model_abstention(self):
        document = Document(
            page_content="The listed vehicle is covered for fire damage.",
            metadata={"source": "/documents/motor.pdf", "page": 0, "access_scope": "public"},
        )
        with (
            patch.dict(os.environ, {"RAG_TARGET": "RAG.rag_service:get_answer"}),
            patch.object(rag_service, "hybrid_search", return_value=[document]),
            patch.object(
                rag_service.ChatPromptTemplate,
                "from_messages",
                return_value=_FakePrompt(status="ABSTAIN"),
            ),
            patch.object(rag_service, "ChatOpenAI") as chat_model,
        ):
            chat_model.return_value.with_structured_output.return_value = object()
            result = target({"question": "Is theft covered?"})

        self.assertEqual(result["status"], "ABSTAIN")


if __name__ == "__main__":
    unittest.main()
