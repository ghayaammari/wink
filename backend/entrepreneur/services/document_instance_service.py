"""Charge une instance de document depuis le coffre-fort. Fin de la phase 1.

Seul point d'entree de la chaine : `document_version_id` -> blocs decoupes et
rattaches au gabarit. C'est ici, et ici seulement, qu'on lit la base et qu'on
telecharge le fichier.

Le contrat est la separation deja en place dans le projet
(`document_generation_validation` / `document_generation_validation_service`) :
le backend lit, l'agent ne lit pas. Ici tout tient dans une fonction.

## Le controle d'acces n'est pas fait ici

Pas de `user`, pas de `project_id`, pas de `get_owned_project`. Un audit est un
travail de fond lance par une route, qui a deja verifie la propriete ; le
doubler ici ferait porter au service une connaissance de l'authentification
qu'il n'a pas. Qui peut appeler quoi est du ressort de la route.

## Un document hors perimetre ne doit pas casser le lot

Un `.txt` au lieu d'un PDF, un PDF chiffre, un PDF sans signet : ces cas
existent dans le coffre-fort. Ils ne lèvent pas -- ils renvoient une instance
`analysable = False` avec un motif, parce qu'un rapport partiel qui a l'air
complet est pire qu'un document declare hors perimetre.
"""
from __future__ import annotations

import logging

from agents.shared.document_processing.document_instance.bloc_splitter import splitter
from agents.shared.document_processing.document_instance.candidats_gabarit import (
    candidats_gabarit,
)
from agents.shared.document_processing.document_instance.hierarchie_builder import attribuer
from agents.shared.document_processing.document_instance.instance import (
    BLOQUANT_AUCUN_SIGNET,
    BLOQUANT_AUCUNE_ANCRE,
    BLOQUANT_PAS_UN_PDF,
    InstanceDocument,
)
from agents.shared.document_processing.document_instance.pdf_text_extractor import (
    ExtractionPdfError,
    extraire,
)
from backend.entrepreneur.models.document import Document
from backend.entrepreneur.models.document_version import DocumentVersion

logger = logging.getLogger(__name__)

# Reutilise `_fetch_version_bytes` plutot que de reecrire le `try/except`
# requests : sa docstring dit explicitement que c'est le seul vrai risque de
# divergence, et l'URL signee doit etre regeneree depuis `cloudinary_public_id`.
from backend.entrepreneur.services.document_vault_service import (  # noqa: E402
    _fetch_version_bytes,
)


def charger_instance(db, document_version_id) -> InstanceDocument:
    """Decoupe et rattache une version de document du coffre-fort."""
    ligne = (
        db.query(DocumentVersion, Document)
        .join(Document, Document.id == DocumentVersion.document_id)
        .filter(DocumentVersion.id == document_version_id)
        .first()
    )
    if ligne is None:
        raise DocumentVersionIntrouvableError(
            f"Version de document introuvable : {document_version_id}"
        )
    version, document = ligne

    instance = InstanceDocument(
        document_id=str(document.id),
        document_version_id=str(version.id),
        document_type=document.document_type,
        version_number=version.version_number,
        original_filename=version.original_filename,
    )

    if (version.mime_type or "") and "pdf" not in version.mime_type.lower():
        instance.bloquant = BLOQUANT_PAS_UN_PDF
        instance.message_bloquant = (
            f"Le fichier est un {version.mime_type}, pas un PDF. "
            f"Non analysable par le decoupage."
        )
        return instance

    try:
        contenu, _nom, _mime = _fetch_version_bytes(version)
    except Exception as exc:  # noqa: BLE001 -- reseau/Cloudinary
        logger.exception("Telechargement impossible du document %s", document_version_id)
        instance.bloquant = BLOQUANT_PAS_UN_PDF
        instance.message_bloquant = f"Fichier inaccessible : {exc}"
        return instance

    try:
        extraction = extraire(contenu)
    except ExtractionPdfError as exc:
        logger.info("PDF non analysable %s : %s", document_version_id, exc)
        instance.bloquant = BLOQUANT_PAS_UN_PDF
        instance.message_bloquant = str(exc)
        return instance

    instance.nb_pages = len(extraction.pages)
    instance.pages = list(extraction.pages)
    instance.nb_caracteres = len(extraction.texte)

    if not extraction.ancres:
        instance.bloquant = BLOQUANT_AUCUN_SIGNET
        instance.message_bloquant = (
            "Le PDF ne porte aucun signet : il n'y a aucun titre d'article ou de "
            "clause auquel rattacher le texte. Document upload ou ancien moteur de "
            "rendu ?"
        )
        return instance

    blocs = splitter(extraction)
    instance.blocs = blocs

    if blocs and not any(b.trouve_dans_pdf for b in blocs):
        instance.bloquant = BLOQUANT_AUCUNE_ANCRE
        instance.message_bloquant = (
            f"Aucun des {len(extraction.ancres)} titres du PDF n'a pu etre localise "
            f"dans le texte : le document ne peut pas etre decoupe."
        )
        return instance

    attribuer(blocs, candidats_gabarit(db, document.document_type))
    return instance


class DocumentVersionIntrouvableError(Exception):
    """Aucun DocumentVersion ne porte cet identifiant."""
