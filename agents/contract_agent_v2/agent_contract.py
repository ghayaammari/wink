"""ContractAgent unifié pour le Pacte de fondateurs et les Statuts.

L'agent fonctionne en deux temps : une boucle interne collecte les faits via
les tools, puis un second appel LLM rédige la réponse utilisateur à partir d'un
texte lisible sans JSON technique, citations ni étapes internes. Il ne lit
jamais `document_generation_sessions` et ne résout jamais un article dans
`legal_texts`. Le type de document et les identifiants techniques présents dans
le contexte sont protégés avant l'exécution des tools.
"""
from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from agents.config.loader import get_llm_config, get_prompts
from agents.contract_agent_v2.tools.explain_article import explain_article as _explain_article
from agents.contract_agent_v2.tools.explain_clause import explain_clause as _explain_clause
from agents.contract_agent_v2.tools.get_clause_content import get_clause_content as _get_clause_content
from agents.contract_agent_v2.tools.list_article_clauses import list_article_clauses as _list_article_clauses
from agents.contract_agent_v2.tools.list_document_articles import list_document_articles as _list_document_articles
from agents.contract_agent_v2.tools.resolve_article_reference import resolve_article_reference as _resolve_article_reference
from agents.contract_agent_v2.tools.resolve_clause_reference import resolve_clause_reference as _resolve_clause_reference

if TYPE_CHECKING:
    from agents.shared.groq_runtime.react_agent_runner import ConversationMessage

logger = logging.getLogger("contract_agent_v2")

_MAX_TOOL_ITERATIONS = 10
_GENERIC_WORDS = {
    "a",
    "article",
    "cette",
    "ce",
    "clause",
    "dans",
    "de",
    "du",
    "elle",
    "explique",
    "expliquer",
    "la",
    "le",
    "les",
    "lui",
    "moi",
    "que",
    "quest",
    "signifie",
}


class ContractAgentError(Exception):
    """Erreur d'orchestration du ContractAgent."""


class ContractAgentResult(BaseModel):
    reponse: str
    status: str = "ok"
    sources: list[dict[str, Any]] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)


class _FinalResponse(BaseModel):
    reponse: str
    status: Literal["ok", "needs_clarification", "error"] = "ok"


class _CollectionResponse(BaseModel):
    """Sortie de la boucle de collecte, ignoree par la redaction finale."""

    status: Literal["ready", "needs_clarification"] = "ready"


def _normaliser_question(question: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", question.casefold()).strip()


def _question_generique(question: str) -> bool:
    tokens = set(_normaliser_question(question).split())
    return not (tokens - _GENERIC_WORDS)


_DOCUMENTS_CONTRACTUELS = {"pacte_fondateurs", "statuts"}


def _documents_mentionnes(question: str) -> set[str]:
    """Documents explicitement nommes par le message, sans interpretation LLM.

    La detection est volontairement lexicale et limitee aux deux documents
    gere par le ContractAgent. Elle sert uniquement a detecter un conflit
    avec le document de la page ; elle ne choisit ni ne remplace jamais le
    ``document_type`` du contexte.
    """
    texte = question.casefold()
    mentions: set[str] = set()
    if re.search(r"\bpacte(?:\s+de\s+fondateurs)?\b", texte):
        mentions.add("pacte_fondateurs")
    if re.search(r"\bstatuts?\b", texte):
        mentions.add("statuts")
    return mentions


def _history_valide(history: list[dict[str, Any]] | None) -> list[ConversationMessage]:
    result: list[ConversationMessage] = []
    for message in history or []:
        role = message.get("role")
        content = message.get("content")
        if role in {"user", "assistant"} and isinstance(content, str):
            result.append({"role": role, "content": content})
    return result


class ContractAgent:
    """Point d'entrée unique pour les questions contractuelles Pacte/Statuts."""

    def __init__(self, db: Session, *, context: dict[str, Any] | None = None) -> None:
        self.db = db
        self.context = dict(context or {})
        self._sources: list[dict[str, Any]] = []
        self._source_keys: set[tuple[str, str]] = set()
        # Codes techniques vus par le LLM pendant la boucle ReAct. Ils sont
        # conserves pour permettre les appels suivants aux tools, mais ne
        # doivent jamais sortir dans la reponse utilisateur.
        self._technical_labels: dict[str, str] = {}
        self._last_article_resolution: dict[str, Any] | None = None
        # Résultats bruts conservés pour le rendu texte final. Ils ne sont
        # jamais transmis tels quels au LLM redacteur.
        self._tool_results: list[dict[str, Any]] = []
        self._final_constraints: list[str] = []

    def _document_type(self, value: str | None) -> str | None:
        """Le contexte de page est la source de vérité du type de document."""
        return self.context.get("document_type") or value

    def _collect_technical_codes(self, valeur: Any) -> None:
        """Retient les identifiants techniques vus par le LLM.

        Le modele a besoin de ``code_clause`` pour enchainer une resolution,
        une lecture de contenu ou une explication. On le conserve donc en
        interne, puis on le retire de la reponse finale (voir
        ``_sanitize_reponse``).
        """
        if isinstance(valeur, dict):
            for cle in ("code_clause", "code_section", "clause_library_id"):
                code = valeur.get(cle)
                if not isinstance(code, str) or not code:
                    continue
                label = valeur.get("titre_clause") or valeur.get("titre") or valeur.get("article_title") or ""
                self._technical_labels.setdefault(code, str(label))
            for enfant in valeur.values():
                self._collect_technical_codes(enfant)
        elif isinstance(valeur, list):
            for enfant in valeur:
                self._collect_technical_codes(enfant)

    def _sanitize_reponse(self, reponse: str) -> str:
        """Retire les codes techniques avant retour au frontend.

        Le prompt interdit deja leur affichage, mais le modele peut malgré tout
        recopier un champ de tool. Cette barriere de sortie est deterministe :
        elle ne laisse passer aucun ``code_clause``/``code_section`` connu du
        tour, tout en conservant les titres et references lisibles.
        """
        resultat = reponse
        for code, label in sorted(self._technical_labels.items(), key=lambda item: len(item[0]), reverse=True):
            echappe = re.escape(code)
            # Forme habituelle : « — code 'transfert_siege' ».
            resultat = re.sub(
                rf"(?i)(?:\s*[|\-–—:,]\s*)?(?:code|code_clause|code_section)\s*"
                rf"(?:n[°o]\s*)?[:=]?\s*[`'\"]{echappe}[`'\"]",
                "",
                resultat,
            )
            # Forme brute : le code apparait seul dans une phrase.
            remplacement = f"« {label} »" if label else "la clause"
            resultat = re.sub(
                rf"(?<![A-Za-z0-9_]){echappe}(?![A-Za-z0-9_])",
                remplacement,
                resultat,
                flags=re.IGNORECASE,
            )
        # Nettoie les séparateurs devenus vides apres suppression du marqueur.
        resultat = re.sub(r"[ \t]+([,.;:)])", r"\1", resultat)
        resultat = re.sub(r"[ \t]+(?=$|\n)", "", resultat)
        return resultat

    def _collect_sources(self, resultat: dict[str, Any]) -> None:
        self._record_tool_result(resultat)
        self._collect_technical_codes(resultat)
        for source in resultat.get("sources", []):
            if not isinstance(source, dict):
                continue
            source_type = str(source.get("source_type", ""))
            source_id = str(source.get("source_id", ""))
            key = (source_type, source_id)
            if key in self._source_keys:
                continue
            self._source_keys.add(key)
            self._sources.append(source)

    def _reset_turn(self) -> None:
        self._last_article_resolution = None
        self._tool_results = []
        self._final_constraints = []
        self._technical_labels = {}
        self._sources = []
        self._source_keys = set()

    def _record_tool_result(self, resultat: dict[str, Any]) -> None:
        if isinstance(resultat, dict):
            self._tool_results.append(resultat)
            self._collect_technical_codes(resultat)

    @staticmethod
    def _document_label(document_type: Any) -> str:
        if document_type == "pacte_fondateurs":
            return "Pacte de fondateurs"
        if document_type == "statuts":
            return "Statuts"
        return str(document_type) if document_type else "document non précisé"

    @staticmethod
    def _candidate_title(candidate: dict[str, Any]) -> str | None:
        for key in ("article_title", "titre_clause", "title", "libelle", "titre"):
            value = candidate.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    def _render_result_fact(self, resultat: dict[str, Any]) -> str | None:
        """Convertit un résultat de tool en faits lisibles, sans JSON interne."""
        lines: list[str] = []
        status = str(resultat.get("status", ""))

        # Résolution d'article : candidats ou article absent.
        candidates = resultat.get("candidates")
        if isinstance(candidates, list) and any(
            isinstance(candidate, dict)
            and ("article_title" in candidate or "article_reference" in candidate)
            for candidate in candidates
        ):
            if status == "ambiguous":
                lines.append("Plusieurs articles correspondent à la demande.")
            elif status == "not_found":
                lines.append("Aucun article ne correspond exactement à la demande.")
            else:
                lines.append("Article identifié :")
            for candidate in candidates:
                if not isinstance(candidate, dict):
                    continue
                title = self._candidate_title(candidate)
                if title:
                    lines.append(f"- {title}")

        # Résolution de clause : candidats ou clause absente.
        if isinstance(candidates, list) and any(
            isinstance(candidate, dict) and "titre_clause" in candidate
            for candidate in candidates
        ):
            if status == "ambiguous":
                lines.append("Plusieurs clauses correspondent à la demande.")
            elif status == "not_found":
                lines.append("Aucune clause ne correspond exactement à la demande.")
            else:
                lines.append("Clause identifiée :")
            for candidate in candidates:
                if not isinstance(candidate, dict):
                    continue
                title = self._candidate_title(candidate)
                if title:
                    lines.append(f"- {title}")

        # Liste d'articles du document.
        articles = resultat.get("articles")
        available_articles = resultat.get("available_articles")
        if not isinstance(articles, list):
            articles = available_articles if isinstance(available_articles, list) else []
        if articles:
            lines.append("Articles disponibles :")
            for article in articles:
                if not isinstance(article, dict):
                    continue
                title = self._candidate_title(article)
                if title:
                    lines.append(f"- {title}")

        # Liste des clauses d'un article.
        clauses = resultat.get("clauses")
        if isinstance(clauses, list) and clauses:
            lines.append("Clauses disponibles :")
            for clause in clauses:
                if not isinstance(clause, dict):
                    continue
                title = self._candidate_title(clause)
                if title:
                    lines.append(f"- {title}")

        # Texte et explication d'une clause.
        clause_title = resultat.get("titre_clause")
        texte_clause = resultat.get("texte_clause")
        if isinstance(clause_title, str) and isinstance(texte_clause, str) and texte_clause.strip():
            lines.append(f'Texte de la clause « {clause_title} » :')
            lines.append(texte_clause.strip())
        explication = resultat.get("explication")
        if isinstance(explication, str) and explication.strip():
            if resultat.get("article_title"):
                lines.append("Synthèse de l'article :")
            else:
                lines.append("Éléments d'explication disponibles :")
            lines.append(explication.strip())

        # Sections statiques d'un article : titres et texte, jamais les codes.
        static_sections = resultat.get("static_sections")
        if isinstance(static_sections, list) and static_sections:
            lines.append("Autres contenus de l'article :")
            for section in static_sections:
                if not isinstance(section, dict):
                    continue
                title = section.get("titre_affiche") or section.get("titre")
                content = section.get("texte_statique")
                if isinstance(title, str) and title.strip():
                    lines.append(f"- {title.strip()}")
                    if isinstance(content, str) and content.strip():
                        lines.append(content.strip())

        # Message métier direct (aucun code technique ni trace de tool).
        if not lines:
            message = resultat.get("message")
            if isinstance(message, str) and message.strip():
                lines.append(message.strip())
            error = resultat.get("erreur")
            if isinstance(error, str) and error.strip():
                lines.append(f"Information disponible : {error.strip()}")

        if not lines:
            return None
        return self._sanitize_reponse("\n".join(lines))

    def _render_final_context(self, question: str) -> str:
        """Construit le texte unique remis au redacteur final.

        Aucun JSON, tool, code technique, identifiant, nom de variable ou
        citation n'est transmis dans ce texte. Les sources restent dans
        ``self._sources`` et seront ajoutees a la reponse apres redaction.
        """
        lines = [
            "Question utilisateur :",
            question.strip(),
            "",
            f"Document actif : {self._document_label(self.context.get('document_type'))}",
        ]
        if self._final_constraints:
            lines.extend(["", "Consignes de résolution :"])
            lines.extend(f"- {constraint}" for constraint in self._final_constraints)

        rendered_facts: list[str] = []
        for resultat in self._tool_results:
            fact = self._render_result_fact(resultat)
            if fact and fact not in rendered_facts:
                rendered_facts.append(fact)
        if rendered_facts:
            lines.extend(["", "Données disponibles :"])
            lines.extend(rendered_facts)
        else:
            lines.extend(
                [
                    "",
                    "Données disponibles :",
                    "Aucune donnée précise n'a encore été collectée.",
                ]
            )
        return "\n".join(lines)

    def _require_document_type(self, value: str | None) -> str | None:
        document_type = self._document_type(value)
        if document_type in {None, ""}:
            return None
        return document_type

    def _document_conflit(self, question: str) -> str | None:
        """Retourne le document explicite en conflit, ou ``"ambigu"``.

        Le document du contexte reste immuable. Une mention explicite d'un
        autre document n'est donc jamais utilisee pour remplacer le
        ``document_type`` : elle sert seulement a expliquer la limite du
        contexte courant a l'utilisateur.
        """
        document_courant = self.context.get("document_type")
        if document_courant not in _DOCUMENTS_CONTRACTUELS:
            return None
        mentions = _documents_mentionnes(question)
        if not mentions:
            return None
        if len(mentions) > 1:
            return "ambigu"
        mention = next(iter(mentions))
        return mention if mention != document_courant else None

    def _record_constraint(self, constraint: str) -> None:
        if constraint and constraint not in self._final_constraints:
            self._final_constraints.append(constraint)

    def _prepare_document_conflict(self, question: str) -> bool:
        """Collecte les faits d'un conflit sans rédiger la réponse.

        Le redacteur finalappera ensuite une seule fois avec ces contraintes.
        Le document actif reste immuable ; aucune réponse textuelle déterministe
        n'est renvoyée à ce stade.
        """
        conflit = self._document_conflit(question)
        if conflit is None:
            return False

        document_courant = self.context.get("document_type")
        if conflit == "ambigu":
            self._record_constraint(
                "La question mentionne les deux documents ; demande un choix sans "
                "expliquer le routage interne."
            )
            return True

        articles_resultat = _list_document_articles(self.db, document_type=document_courant)
        self._record_tool_result(articles_resultat)
        self._record_constraint(
            f"Réponds directement sur le document actif : "
            f"{self._document_label(document_courant)}. "
            f"La question mentionne un autre document ; ne change jamais le document actif."
        )
        return True

    def _context_values(self) -> dict[str, dict[str, Any]]:
        values = self.context.get("values_by_clause")
        return values if isinstance(values, dict) else {}

    def _build_tools(self, question: str) -> list[Any]:
        """Crée des wrappers liés à la session DB et au contexte courant."""

        def resolve_clause_reference(
            document_type: str,
            query: str | None = None,
            current_clause_code: str | None = None,
            selected_text: str | None = None,
        ) -> dict[str, Any]:
            """Résout une clause par code, titre ou contexte avant toute explication."""
            document_type = self._require_document_type(document_type)
            if document_type is None:
                resultat = {
                    "status": "needs_clarification",
                    "message": "Précisez si la question concerne le Pacte ou les Statuts.",
                }
                self._record_tool_result(resultat)
                return resultat
            if current_clause_code is None and _question_generique(query or ""):
                current_clause_code = self.context.get("clause_code")
            if selected_text is None:
                selected_text = self.context.get("selected_text")
            resultat = _resolve_clause_reference(
                self.db,
                document_type=document_type,
                query=query,
                current_clause_code=current_clause_code,
                selected_text=selected_text,
            )
            self._collect_sources(resultat)
            return resultat

        def get_clause_content(document_type: str, code_clause: str) -> dict[str, Any]:
            """Lit le texte exact et les variables d'une clause déjà résolue."""
            document_type = self._require_document_type(document_type)
            if document_type is None:
                resultat = {
                    "erreur": "Précisez si la clause concerne le Pacte ou les Statuts."
                }
                self._record_tool_result(resultat)
                return resultat
            resultat = _get_clause_content(
                self.db,
                document_type=document_type,
                code_clause=code_clause,
            )
            self._collect_sources(resultat)
            return resultat

        def explain_clause(
            document_type: str,
            code_clause: str,
            values: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            """Explique une clause résolue avec ses valeurs et ses critères."""
            document_type = self._require_document_type(document_type)
            if document_type is None:
                resultat = {
                    "erreur": "Précisez si la clause concerne le Pacte ou les Statuts."
                }
                self._record_tool_result(resultat)
                return resultat
            if code_clause == "" and self.context.get("clause_code") and _question_generique(question):
                code_clause = self.context["clause_code"]
            if values is None:
                values = self._context_values().get(code_clause, {})
            resultat = _explain_clause(
                self.db,
                document_type=document_type,
                code_clause=code_clause,
                values=values,
            )
            self._collect_sources(resultat)
            return resultat

        def resolve_article_reference(
            document_type: str,
            query: str | None = None,
            article_reference: str | None = None,
            current_article_reference: str | None = None,
            article_title: str | None = None,
        ) -> dict[str, Any]:
            """Résout un article du document par titre ou référence avant toute explication."""
            document_type = self._require_document_type(document_type)
            if document_type is None:
                resultat = {
                    "status": "needs_clarification",
                    "message": "Précisez si l’article concerne le Pacte ou les Statuts.",
                }
                self._record_tool_result(resultat)
                return resultat
            if current_article_reference is None and _question_generique(query or ""):
                current_article_reference = self.context.get("article_reference")
            resultat = _resolve_article_reference(
                self.db,
                document_type=document_type,
                query=query,
                article_reference=article_reference,
                current_article_reference=current_article_reference,
                article_title=article_title,
            )
            self._last_article_resolution = resultat
            if resultat.get("status") == "not_found":
                # La liste est attachée au même tour pour que l'agent puisse
                # proposer un choix même si le modèle n'appelle pas explicitement
                # list_document_articles ensuite.
                choix = _list_document_articles(self.db, document_type=document_type)
                resultat["available_articles"] = choix.get("articles", [])
                if choix.get("status") == "ok":
                    resultat["message"] = (
                        "L’article demandé n’a pas été trouvé. "
                        "Quel article de ce document souhaitez-vous comprendre ?"
                    )
            self._collect_sources(resultat)
            return resultat

        def list_document_articles(document_type: str) -> dict[str, Any]:
            """Liste les articles disponibles lorsqu'un article n'a pas été trouvé."""
            document_type = self._require_document_type(document_type)
            if document_type is None:
                resultat = {
                    "status": "needs_clarification",
                    "message": "Précisez si vous souhaitez la liste des articles du Pacte ou des Statuts.",
                }
                self._record_tool_result(resultat)
                return resultat
            resultat = _list_document_articles(self.db, document_type=document_type)
            self._collect_sources(resultat)
            return resultat

        def list_article_clauses(document_type: str, article_reference: str) -> dict[str, Any]:
            """Liste les clauses et variantes d'un article déjà résolu."""
            document_type = self._require_document_type(document_type)
            if document_type is None:
                resultat = {
                    "status": "needs_clarification",
                    "message": "Précisez si l’article concerne le Pacte ou les Statuts.",
                }
                self._record_tool_result(resultat)
                return resultat
            if article_reference == "" and _question_generique(question):
                article_reference = self.context.get("article_reference") or article_reference
            resultat = _list_article_clauses(
                self.db,
                document_type=document_type,
                article_reference=article_reference,
            )
            self._collect_sources(resultat)
            return resultat

        def explain_article(
            document_type: str,
            article_reference: str,
            values_by_clause: dict[str, dict[str, Any]] | None = None,
            include_clause_explanations: bool = True,
        ) -> dict[str, Any]:
            """Explique un article résolu et synthétise ses clauses liées."""
            document_type = self._require_document_type(document_type)
            if document_type is None:
                resultat = {
                    "status": "needs_clarification",
                    "message": "Précisez si l’article concerne le Pacte ou les Statuts.",
                }
                self._record_tool_result(resultat)
                return resultat
            if (
                article_reference == ""
                and self.context.get("article_reference")
                and _question_generique(question)
            ):
                article_reference = self.context["article_reference"]
            if values_by_clause is None:
                values_by_clause = self._context_values()
            resultat = _explain_article(
                self.db,
                document_type=document_type,
                article_reference=article_reference,
                values_by_clause=values_by_clause,
                include_clause_explanations=include_clause_explanations,
            )
            self._collect_sources(resultat)
            return resultat

        # Les noms de fonctions doivent correspondre aux tool schemas.
        return [
            resolve_clause_reference,
            get_clause_content,
            explain_clause,
            resolve_article_reference,
            list_document_articles,
            list_article_clauses,
            explain_article,
        ]

    def _context_message(self, question: str) -> str:
        lines = ["[Contexte contractuel — valeurs autorisées]"]
        for key in (
            "document_type",
            "section_code",
            "clause_code",
            "article_reference",
            "article_title",
            "selected_text",
        ):
            value = self.context.get(key)
            if value not in (None, ""):
                lines.append(f"{key}={value}")
        lines.append(
            "Utilise uniquement ces valeurs pour le type de document et les identifiants déjà fournis."
        )
        lines.append(f"Question utilisateur : {question}")
        return "\n".join(lines)

    def _compose_final_answer(
        self,
        *,
        question: str,
        history: list[dict[str, Any]] | None,
    ) -> ContractAgentResult:
        """Rédige la réponse utilisateur à partir des faits déjà collectés.

        Le LLM final ne voit ni la boucle ReAct, ni les tools, ni les résultats
        JSON : uniquement la question et le texte lisible construit par
        ``_render_final_context``. Les sources sont ajoutées ensuite, sans
        laisser le modèle les inventer.
        """
        rendered_context = self._render_final_context(question)
        messages = _history_valide(history)
        messages.append({"role": "user", "content": rendered_context})

        config = get_llm_config()["contract_agent_v2"].get("final")
        if not config:
            config = get_llm_config()["contract_agent_v2"]["conversation"]
        system_prompt = get_prompts()["contract_agent_v2"]["final_system"]

        try:
            from agents.shared.groq_runtime.react_agent_runner import (
                ReactAgentError,
                run_react_agent_conversation,
            )
        except ImportError as exc:
            raise ContractAgentError(
                "Le runner Groq partagé est requis pour rédiger la réponse finale."
            ) from exc

        try:
            final = run_react_agent_conversation(
                model=config["model"],
                temperature=config["temperature"],
                system_prompt=system_prompt,
                tools=[],
                response_format=_FinalResponse,
                messages=messages,
                recursion_limit=_MAX_TOOL_ITERATIONS,
            )
        except ReactAgentError as exc:
            raise ContractAgentError(str(exc)) from exc

        return ContractAgentResult(
            reponse=self._sanitize_reponse(final.reponse.strip()),
            status=final.status,
            sources=list(self._sources),
            context=self.context,
        )

    def answer(
        self,
        *,
        question: str,
        history: list[dict[str, Any]] | None = None,
    ) -> ContractAgentResult:
        """Collecte les faits avec les tools, puis rédige via un second LLM."""
        self._reset_turn()
        question = question.strip()
        if not question:
            return ContractAgentResult(
                reponse="Que souhaitez-vous comprendre dans le Pacte ou les Statuts ?",
                status="needs_clarification",
                context=self.context,
            )

        # Un conflit est collecté déterministement, mais sa réponse est
        # également rédigée par le LLM final via _compose_final_answer.
        if self._prepare_document_conflict(question):
            return self._compose_final_answer(question=question, history=history)

        config = get_llm_config()["contract_agent_v2"]["conversation"]
        prompts = get_prompts()["contract_agent_v2"]
        system_prompt = prompts.get("collection_system", prompts["system"])
        messages = _history_valide(history)
        messages.append({"role": "user", "content": self._context_message(question)})
        tools = self._build_tools(question)

        try:
            from agents.shared.groq_runtime.react_agent_runner import (
                ReactAgentError,
                run_react_agent_conversation,
            )
        except ImportError as exc:
            raise ContractAgentError(
                "Le runner Groq partagé est requis pour exécuter le ContractAgent."
            ) from exc

        try:
            # Cette première boucle sert uniquement à collecter les faits. Sa
            # sortie structurée n'est pas renvoyée à l'utilisateur.
            run_react_agent_conversation(
                model=config["model"],
                temperature=config["temperature"],
                system_prompt=system_prompt,
                tools=tools,
                response_format=_CollectionResponse,
                messages=messages,
                recursion_limit=_MAX_TOOL_ITERATIONS,
            )
        except ReactAgentError as exc:
            if not self._tool_results:
                raise ContractAgentError(str(exc)) from exc
            logger.warning(
                "La collecte ContractAgent a échoué mais des faits partiels sont disponibles ; "
                "la rédaction finale est tentée.",
                exc_info=True,
            )

        return self._compose_final_answer(question=question, history=history)


def answer_message(
    db: Session,
    *,
    question: str,
    history: list[dict[str, Any]] | None = None,
    context: dict[str, Any] | None = None,
) -> ContractAgentResult:
    """Entrée fonctionnelle pour l'intégration future de l'orchestrateur."""
    return ContractAgent(db, context=context).answer(question=question, history=history)
