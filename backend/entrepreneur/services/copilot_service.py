"""Logique metier du copilot entrepreneur -- conversations (creer/lister/lire)

et envoi de message dans une conversation. Construit LES 4 jeux de tools historiques (compliance_agent,
administrative_agent, matching_copilot, matching_investisseur_copilot) et
l'orchestrateur route aussi vers le ContractAgent unifié lorsqu'un message
porte le contexte pacte_fondateurs/statuts. Un seul jeu sert reellement par
appel. Puis verification d'ancrage independante avant de persister le tour
complet dans la conversation.

Revient sur la decision V1 "pas de persistance, le frontend renvoie tout
l'historique a chaque appel" -- demande explicite du 20/09/2026 : plusieurs
conversations nommees par projet, listees dans une barre laterale (voir
ProjectCopilotConversation pour le choix JSONB plutot qu'une table
`copilot_messages`).
"""
from uuid import UUID

from sqlalchemy.orm import Session

from agents.orchestrator.copilot_agent_service import CopilotAgentError, answer_message, verifier_reponse
from agents.shared.groq_runtime.react_agent_runner import ConversationMessage
from backend.entrepreneur.models.document_generation_session import DocumentGenerationSession
from backend.entrepreneur.models.project_copilot_conversation import ProjectCopilotConversation
from backend.entrepreneur.schemas.copilot_schemas import (
    CopilotConversationDetail,
    CopilotConversationSummary,
    CopilotMessage,
    CopilotMessageContext,
    CopilotMessageResponse,
)
from backend.entrepreneur.services.administrative_agent_tools_service import build_administrative_agent_tools
from backend.matching.services.matching_copilot_tools_service import build_matching_copilot_tools
from backend.matching.services.matching_investisseur_copilot_tools_service import (
    build_matching_investisseur_copilot_tools,
)
from backend.entrepreneur.services.compliance_agent_tools_service import build_compliance_agent_tools
from backend.entrepreneur.services.project_service import get_owned_project
from backend.shared.models.user import User

_TITRE_PAR_DEFAUT = "Nouvelle conversation"
_LONGUEUR_MAX_TITRE = 60


class CopilotConversationError(Exception):
    """Erreur metier propre aux conversations du copilot (fichier dedie,

    distincte de ProjectError -- une conversation peut exister/appartenir
    au bon projet mais ne pas correspondre a ce qu'on cherche, ce n'est pas
    une erreur de projet)."""


class CopilotConversationNotFoundError(CopilotConversationError):
    pass


def _get_owned_conversation(
    db: Session, user: User, project_id: UUID, conversation_id: UUID
) -> ProjectCopilotConversation:
    """Meme garde que get_owned_project, un niveau plus bas : verifie que la

    conversation existe ET appartient bien a CE projet (donc, transitivement
    via get_owned_project, a cet utilisateur) -- sans ca, deviner un UUID de
    conversation suffirait a lire la conversation d'un autre entrepreneur.
    """
    get_owned_project(db, user, project_id)
    conversation = (
        db.query(ProjectCopilotConversation)
        .filter(
            ProjectCopilotConversation.id == conversation_id,
            ProjectCopilotConversation.project_id == project_id,
        )
        .first()
    )
    if conversation is None:
        raise CopilotConversationNotFoundError("Conversation introuvable.")
    return conversation


def _normalise_topics(primary_topic: str, topics: list[str] | None) -> list[str]:
    """Retourne une liste de topics sans doublon, en gardant le principal en premier."""
    valeurs = [primary_topic]
    for topic in topics or []:
        if topic and topic not in valeurs:
            valeurs.append(topic)
    return valeurs


def _validate_document_session(db: Session, project_id: UUID, document_session_id: UUID | None) -> None:
    """Verifie qu'une session de document optionnelle appartient au projet courant."""
    if document_session_id is None:
        return
    session = db.get(DocumentGenerationSession, document_session_id)
    if session is None or session.project_id != project_id:
        raise CopilotConversationError("Session de document introuvable pour ce projet.")


def create_conversation(
    db: Session,
    user: User,
    project_id: UUID,
) -> CopilotConversationSummary:
    """Cree une conversation vide, sans topic de depart.

    Le routage et les topics sont portes par chaque message envoye ensuite
    (voir ``send_message``). ``primary_topic`` reste initialise a ``general``
    et la colonne SQL est conservee pour compatibilite/affichage, mais elle
    ne sert plus a deduire un document ni a choisir un agent.
    """
    get_owned_project(db, user, project_id)
    conversation = ProjectCopilotConversation(
        project_id=project_id,
        titre=_TITRE_PAR_DEFAUT,
        primary_topic="general",
        topics=["general"],
        document_session_id=None,
        messages=[],
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return CopilotConversationSummary.model_validate(conversation)


def list_conversations(db: Session, user: User, project_id: UUID) -> list[CopilotConversationSummary]:
    get_owned_project(db, user, project_id)
    conversations = (
        db.query(ProjectCopilotConversation)
        .filter(ProjectCopilotConversation.project_id == project_id)
        # Plus recemment active en premier -- comme l'historique de Claude,
        # pas un tri par date de creation (une vieille conversation qu'on
        # reprend aujourd'hui doit remonter en haut).
        .order_by(ProjectCopilotConversation.updated_at.desc())
        .all()
    )
    return [CopilotConversationSummary.model_validate(c) for c in conversations]


def get_conversation(db: Session, user: User, project_id: UUID, conversation_id: UUID) -> CopilotConversationDetail:
    conversation = _get_owned_conversation(db, user, project_id, conversation_id)
    return CopilotConversationDetail.model_validate(conversation)


def _generer_titre(premier_message: str) -> str:
    """Titre auto-genere a partir du premier message utilisateur de la

    conversation (jamais redemande a l'entrepreneur) -- simple troncature,
    pas d'appel LLM dedie : un titre approximatif suffit pour se repérer
    dans la barre laterale, un appel Groq supplementaire juste pour ca
    serait disproportionne (voir "reste sobre").
    """
    texte = premier_message.strip()
    if len(texte) <= _LONGUEUR_MAX_TITRE:
        return texte
    return texte[:_LONGUEUR_MAX_TITRE].rstrip() + "..."


def _build_agent_context(context: CopilotMessageContext | None) -> dict:
    """Normalise le contexte du message sans deduire un document.

    Le ``primary_topic`` de la conversation n'est plus utilise : une
    conversation peut melanger plusieurs sujets et seul le contexte explicitement
    envoye avec le message courant fait foi. Aucun ``document_type`` n'est
    invente a partir d'un topic absent ou d'une ancienne conversation.
    """
    return context.model_dump(mode="json", exclude_none=True) if context else {}


def send_message(
    db: Session,
    user: User,
    project_id: UUID,
    conversation_id: UUID,
    content: str,
    tronquer_a: int | None = None,
    context: CopilotMessageContext | None = None,
) -> CopilotMessageResponse:
    """Ajoute `content` (nouveau message utilisateur) a la conversation,

    appelle l'agent avec l'historique + ce nouveau message, verifie
    l'ancrage de la reponse, persiste le tour complet (message utilisateur +
    reponse assistant) et renvoie la reponse au frontend.

    `tronquer_a` (voir CopilotMessageRequest) : si fourni, ne garde que les
    messages persistes [0, tronquer_a) comme historique avant d'ajouter ce
    nouveau message -- l'edition d'un message precedent (CopilotPage.tsx)
    supprime ainsi definitivement ce message et tout ce qui suivait, comme
    une regeneration apres edition. Sans ca, la troncature resterait un
    artefact purement cote client : le backend relirait quand meme tout
    l'historique complet stocke en base a chaque appel.

    CopilotAgentError se propage telle quelle jusqu'au router (voir
    copilot_router.py pour sa traduction en 502) -- si l'agent echoue, rien
    n'est persiste (le message utilisateur n'est ajoute qu'une fois la
    reponse obtenue, pas avant), pour ne jamais laisser une conversation
    avec un message utilisateur sans reponse.
    """
    conversation = _get_owned_conversation(db, user, project_id, conversation_id)
    if context and context.document_session_id:
        _validate_document_session(db, project_id, context.document_session_id)
    if context and context.topic:
        conversation.topics = _normalise_topics(
            conversation.primary_topic,
            [*(conversation.topics or []), context.topic],
        )

    messages_persistes = conversation.messages if tronquer_a is None else conversation.messages[:tronquer_a]
    historique: list[CopilotMessage] = [CopilotMessage(**m) for m in messages_persistes]
    conversation_pour_agent: list[ConversationMessage] = [
        {"role": m.role, "content": m.content} for m in historique
    ] + [{"role": "user", "content": content}]

    seen_chunks: list[dict] = []
    tools_conformite = build_compliance_agent_tools(
        db, user, project_id, seen_source_ids=[], seen_chunks=seen_chunks
    )
    tools_reglementaire = build_administrative_agent_tools(
        db, user, project_id, seen_source_ids=[], seen_chunks=seen_chunks
    )
    tools_matching = build_matching_copilot_tools(db, user, project_id)
    tools_matching_investisseur = build_matching_investisseur_copilot_tools(db, user, project_id)
    agent_context = _build_agent_context(context)
    message_context = CopilotMessageContext.model_validate(agent_context) if agent_context else None
    result = answer_message(
        conversation_pour_agent,
        tools_conformite,
        tools_reglementaire,
        tools_matching,
        tools_matching_investisseur,
        db=db,
        context=agent_context,
    )
    verification = verifier_reponse(result.reponse, seen_chunks)

    nouveau_message_utilisateur = CopilotMessage(
        role="user", content=content, context=message_context
    )
    nouveau_message_assistant = CopilotMessage(
        role="assistant",
        content=result.reponse,
        rediriger_vers=result.rediriger_vers,
        ancrage_verifie=verification.ancre if verification is not None else None,
        sources=result.sources,
        context=message_context,
    )
    conversation.messages = [
        *(m.model_dump(mode="json") for m in historique),
        nouveau_message_utilisateur.model_dump(mode="json"),
        nouveau_message_assistant.model_dump(mode="json"),
    ]
    if conversation.titre == _TITRE_PAR_DEFAUT:
        conversation.titre = _generer_titre(content)
    db.add(conversation)
    db.commit()

    return CopilotMessageResponse(
        conversation_id=conversation.id,
        reponse=result.reponse,
        rediriger_vers=result.rediriger_vers,
        ancrage_verifie=nouveau_message_assistant.ancrage_verifie,
        sources=result.sources,
    )
