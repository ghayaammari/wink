"""Tests des tools d'articles du document (Pacte/Statuts)."""
from __future__ import annotations

import os
from importlib.util import find_spec
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

if "DATABASE_URL" not in os.environ:
    driver = "psycopg" if find_spec("psycopg") else "psycopg2"
    os.environ["DATABASE_URL"] = f"postgresql+{driver}://test:test@localhost/test"

from agents.contract_agent_v2.agent_contract import (  # noqa: E402
    ContractAgent,
    _CollectionResponse,
    _FinalResponse,
)
from agents.contract_agent_v2.services.article_reference_resolver import (  # noqa: E402
    resolve_article_reference,
)
from agents.contract_agent_v2.tools import explain_article as explain_tool  # noqa: E402
from agents.contract_agent_v2.tools import list_article_clauses as list_tool  # noqa: E402
from agents.contract_agent_v2.tools import list_document_articles as list_articles_tool  # noqa: E402


class Query:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *_args):
        return self

    def order_by(self, *_args):
        return self

    def all(self):
        return self.rows

    def first(self):
        return self.rows[0] if self.rows else None


class DocumentArticleTests(TestCase):
    def setUp(self):
        self.templates = [
            SimpleNamespace(
                document_type="pacte_fondateurs",
                code_section="titre_article_2",
                article_reference="2",
                titre_affiche="Article 2 - Cessions libres et Cessions interdites",
                ordre=1,
                comportement_section="texte_statique",
                reference_type=None,
                reference_id=None,
                variantes_candidates=None,
                texte_statique=None,
            ),
            SimpleNamespace(
                document_type="pacte_fondateurs",
                code_section="cessions_libres_chapeau",
                article_reference="2",
                titre_affiche="2.1 Cessions libres",
                ordre=2,
                comportement_section="mention_obligatoire",
                reference_type="contract_clauses_library",
                reference_id="clause-1",
                variantes_candidates=None,
                texte_statique=None,
            ),
            SimpleNamespace(
                document_type="pacte_fondateurs",
                code_section="titre_article_3",
                article_reference="3",
                titre_affiche="Article 3 - Clauses limitant les cessions",
                ordre=3,
                comportement_section="texte_statique",
                reference_type=None,
                reference_id=None,
                variantes_candidates=None,
                texte_statique=None,
            ),
        ]
        self.clause = SimpleNamespace(
            id="clause-1",
            document_type="pacte_fondateurs",
            code_clause="cessions_libres_chapeau",
            titre_clause="Cessions libres",
            variables_requises=[{"nom": "delai", "libelle": "délai"}],
        )

        class DB:
            def query(inner_self, model):
                return Query(
                    self.templates
                    if model.__name__ == "DocumentTemplate"
                    else [self.clause]
                )

            def get(inner_self, _model, _identity):
                return self.clause

        self.db = DB()

    def test_resolve_by_display_title(self):
        result = resolve_article_reference(
            self.db,
            document_type="pacte_fondateurs",
            query="Explique l'article Cessions libres et Cessions interdites",
        )
        self.assertEqual(result["status"], "exact")
        self.assertEqual(result["candidates"][0]["article_reference"], "2")

    def test_resolve_statuts_article_by_title(self):
        statuts_rows = [
            SimpleNamespace(
                document_type="statuts",
                code_section="titre_article_3",
                article_reference="3",
                titre_affiche="Article 3 - Dénomination sociale",
                ordre=1,
            )
        ]
        class StatutsDB:
            def query(inner_self, _model):
                return Query(statuts_rows)

        result = resolve_article_reference(
            StatutsDB(),
            document_type="statuts",
            query="Explique l'article Dénomination sociale",
        )
        self.assertEqual(result["status"], "exact")
        self.assertEqual(result["candidates"][0]["article_reference"], "3")

    def test_list_document_articles_returns_headers(self):
        result = list_articles_tool.list_document_articles(
            self.db,
            document_type="pacte_fondateurs",
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(
            [article["article_reference"] for article in result["articles"]],
            ["2", "3"],
        )

    def test_explicit_question_wins_over_page_context(self):
        result = resolve_article_reference(
            self.db,
            document_type="pacte_fondateurs",
            query="Explique l'article 3",
            current_article_reference="2",
        )
        self.assertEqual(result["status"], "exact")
        self.assertEqual(result["candidates"][0]["article_reference"], "3")

    def test_unknown_explicit_article_does_not_fall_back_to_context(self):
        result = resolve_article_reference(
            self.db,
            document_type="pacte_fondateurs",
            query="Explique l'article 99",
            current_article_reference="2",
        )
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["candidates"], [])

    def test_list_uses_document_template_relations(self):
        result = list_tool.list_article_clauses(
            self.db,
            document_type="pacte_fondateurs",
            article_reference="2",
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["clauses"][0]["code_clause"], "cessions_libres_chapeau")

    def test_explain_uses_sections_without_session(self):
        linked = {
            "status": "ok",
            "article_reference": "2",
            "article_title": "Article 2 - Cessions",
            "header_code_section": "titre_article_2",
            "clauses": [
                {
                    "code_section": "cessions_libres_chapeau",
                    "clause_library_id": str(uuid4()),
                    "document_type": "pacte_fondateurs",
                    "code_clause": "cessions_libres_chapeau",
                    "titre_clause": "Cessions libres",
                    "relation_type": "direct",
                    "variables_requises": [],
                }
            ],
            "static_sections": [],
            "errors": [],
        }
        content = {
            "texte_clause": "texte exact",
            "variables_requises": [],
            "criteres_validite": [],
        }
        with (
            patch.object(explain_tool, "list_article_clauses", return_value=linked),
            patch.object(explain_tool, "get_clause_content", return_value=content),
            patch.object(
                explain_tool,
                "explain_clause",
                return_value={"explication": "clause expliquée", "sources": []},
            ),
            patch.object(
                explain_tool,
                "explain_document_article",
                return_value="article expliqué",
            ),
        ):
            result = explain_tool.explain_article(
                self.db,
                document_type="pacte_fondateurs",
                article_reference="2",
            )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["explication"], "article expliqué")

    def test_agent_attaches_available_articles_after_not_found(self):
        agent = ContractAgent(self.db, context={"document_type": "pacte_fondateurs"})
        tools = {tool.__name__: tool for tool in agent._build_tools("Explique l'article 99")}
        result = tools["resolve_article_reference"](
            document_type="pacte_fondateurs",
            query="Explique l'article 99",
        )
        self.assertEqual(result["status"], "not_found")
        self.assertTrue(result["available_articles"])
        self.assertIn("Quel article", result["message"])

    def test_context_document_wins_over_explicit_other_document(self):
        agent = ContractAgent(self.db, context={"document_type": "pacte_fondateurs"})
        self.assertTrue(
            agent._prepare_document_conflict("Explique l'article 5 des statuts")
        )
        rendered = agent._render_final_context("Explique l'article 5 des statuts")
        self.assertIn("Document actif : Pacte de fondateurs", rendered)
        self.assertIn("Articles disponibles", rendered)
        self.assertIn("Article 2", rendered)
        self.assertIn("ne change jamais le document actif", rendered)

    def test_matching_document_has_no_conflict(self):
        agent = ContractAgent(self.db, context={"document_type": "pacte_fondateurs"})
        self.assertFalse(
            agent._prepare_document_conflict("Explique cette clause du pacte")
        )

    def test_both_documents_mentioned_ask_for_clarification(self):
        agent = ContractAgent(self.db, context={"document_type": "pacte_fondateurs"})
        self.assertTrue(
            agent._prepare_document_conflict(
                "Compare l'article 2 du pacte et l'article 5 des statuts"
            )
        )
        rendered = agent._render_final_context(
            "Compare l'article 2 du pacte et l'article 5 des statuts"
        )
        self.assertIn("les deux documents", rendered)

    def test_technical_clause_codes_are_hidden_from_user_response(self):
        agent = ContractAgent(self.db, context={"document_type": "statuts"})
        agent._collect_technical_codes(
            [
                {"code_clause": "siege_social", "titre_clause": "Siège social"},
                {"code_clause": "transfert_siege", "titre_clause": "Transfert du siège"},
            ]
        )
        reponse = agent._sanitize_reponse(
            "1. Siège social — code 'siege_social'\n"
            "2. Transfert du siège — code `transfert_siege`"
        )
        self.assertNotIn("siege_social", reponse)
        self.assertNotIn("transfert_siege", reponse)
        self.assertIn("Siège social", reponse)

    def test_final_llm_receives_readable_facts_without_tool_json(self):
        agent = ContractAgent(self.db, context={"document_type": "statuts"})
        calls = []

        def fake_runner(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                agent._record_tool_result(
                    {
                        "status": "ambiguous",
                        "candidates": [
                            {"code_clause": "siege_social", "titre_clause": "Siège social"}
                        ],
                    }
                )
                return _CollectionResponse(status="ready")
            return _FinalResponse(
                reponse="Voici les clauses disponibles.",
                status="needs_clarification",
            )

        with patch(
            "agents.shared.groq_runtime.react_agent_runner.run_react_agent_conversation",
            side_effect=fake_runner,
        ):
            resultat = agent.answer(
                question="Transfert du siège social",
                history=[],
            )

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1]["tools"], [])
        contenu_final = calls[1]["messages"][-1]["content"]
        self.assertIn("Siège social", contenu_final)
        self.assertNotIn("code_clause", contenu_final)
        self.assertNotIn("siege_social", contenu_final)
        self.assertEqual(resultat.reponse, "Voici les clauses disponibles.")
