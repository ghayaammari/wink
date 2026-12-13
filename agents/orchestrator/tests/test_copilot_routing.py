"""Tests de la Phase 7.1 : le message decide du domaine, le contexte est un indice."""
from __future__ import annotations

import os
from importlib.util import find_spec
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

if "DATABASE_URL" not in os.environ:
    driver = "psycopg" if find_spec("psycopg") else "psycopg2"
    os.environ["DATABASE_URL"] = f"postgresql+{driver}://test:test@localhost/test"

from agents.orchestrator import copilot_agent_service as routing  # noqa: E402
from backend.entrepreneur.schemas.copilot_schemas import (  # noqa: E402
    CopilotConversationCreateRequest,
    CopilotMessageContext,
)
from backend.entrepreneur.services.copilot_service import _build_agent_context  # noqa: E402


class ContextNormalizationTests(TestCase):
    def test_general_context_does_not_infer_a_document(self):
        context = CopilotMessageContext(topic="general", domain="conformite")
        self.assertEqual(
            _build_agent_context(context),
            {"topic": "general", "domain": "conformite"},
        )
        self.assertEqual(_build_agent_context(None), {})

    def test_legacy_creation_fields_are_ignored(self):
        request = CopilotConversationCreateRequest(
            primary_topic="pacte_fondateurs",  # type: ignore[call-arg]
            topics=["pacte_fondateurs"],  # type: ignore[call-arg]
        )
        self.assertEqual(request.model_dump(), {})


class ClassifierTests(TestCase):
    def test_context_is_added_as_a_hint_after_the_message(self):
        captured: dict[str, str] = {}

        def fake_run_react_agent(**kwargs):
            captured.update(kwargs)
            return routing._DomaineClassification(domaine="contract")

        with patch.object(routing, "run_react_agent", side_effect=fake_run_react_agent):
            result = routing._classifier_domaine(
                "Explique cette clause",
                context={"document_type": "pacte_fondateurs", "clause_code": "cession"},
            )

        self.assertEqual(result, "contract")
        self.assertTrue(captured["task_message"].startswith("Explique cette clause"))
        self.assertIn("document_type=pacte_fondateurs", captured["task_message"])
        self.assertIn("Contexte de page", captured["task_message"])

    def test_classifier_failure_keeps_the_historical_fallback(self):
        with self.assertLogs(routing.logger, level="WARNING"):
            with patch.object(routing, "run_react_agent", side_effect=routing.ReactAgentError("boom")):
                self.assertEqual(routing._classifier_domaine("Question"), "conformite")


class AnswerRoutingTests(TestCase):
    def test_contract_context_does_not_force_contract_domain(self):
        messages = [{"role": "user", "content": "Dois-je faire un RGPD ?"}]
        conversation_result = routing.CopilotResponse(reponse="Reponse RGPD")

        with (
            patch.object(routing, "_classifier_domaine", return_value="conformite") as classifier,
            patch.object(routing, "run_react_agent_conversation", return_value=conversation_result),
            patch.object(routing, "ContractAgent") as contract_agent,
        ):
            result = routing.answer_message(
                messages,
                tools_conformite=[],
                tools_reglementaire=[],
                tools_matching=[],
                tools_matching_investisseur=[],
                context={"document_type": "pacte_fondateurs"},
            )

        classifier.assert_called_once_with(
            "Dois-je faire un RGPD ?",
            context={"document_type": "pacte_fondateurs"},
        )
        contract_agent.assert_not_called()
        self.assertEqual(result.reponse, "Reponse RGPD")

    def test_contract_result_keeps_the_original_context_unchanged(self):
        messages = [{"role": "user", "content": "Explique cette clause"}]
        contract_result = SimpleNamespace(
            reponse="Reponse contractuelle",
            sources=[{"source_id": "source-1"}],
        )
        contract_instance = Mock()
        contract_instance.answer.return_value = contract_result
        db = object()

        with (
            patch.object(routing, "_classifier_domaine", return_value="contract"),
            patch.object(routing, "ContractAgent", return_value=contract_instance) as contract_agent,
        ):
            result = routing.answer_message(
                messages,
                tools_conformite=[],
                tools_reglementaire=[],
                tools_matching=[],
                tools_matching_investisseur=[],
                db=db,
                context={"document_type": "pacte_fondateurs"},
            )

        contract_agent.assert_called_once_with(
            db, context={"document_type": "pacte_fondateurs"}
        )
        contract_instance.answer.assert_called_once_with(
            question="Explique cette clause",
            history=[],
        )
        self.assertEqual(result.sources, [{"source_id": "source-1"}])
