"""Decoupe d'un document genere (audit + explication d'un document du coffre-fort).

Trois etapes, dans cet ordre :

1. `pdf_text_extractor` : octets du PDF -> texte, pages, signets. 0 appel LLM.
2. `bloc_splitter`       : texte + signets -> blocs ancre par ancre.
3. `hierarchie_builder`  : blocs + gabarit -> `code_section` de chaque bloc.

Seule l'etape 1 a besoin d'octets. L'etape 2 ne lit que le PDF. L'etape 3 a
besoin du gabarit (`document_templates`) et des reponses de la session, donc de
la base -- et reste a ecrire.

Ne pas confondre avec `service.py` (evenement de ce dossier) qui extrait les
donnees d'un document **importe** par l'utilisateur, pour l'onboarding. Le VLM
n'est necessaire que pour ce cas-la, jamais pour un document que Wink a
genere : son texte est deja dans le PDF, et `pypdf` le lit gratuitement et
exactement.
"""
from agents.shared.document_processing.document_instance.bloc import (
    ANOMALIE_ORDRE_INCOHERENT,
    ANOMALIE_TITRE_ABSENT,
    ANOMALIE_TITRE_DUPLIQUE,
    TYPE_ARTICLE,
    TYPE_CLAUSE,
    TYPE_PREAMBULE,
    TYPE_SECTION,
    BlocAudit,
)
from agents.shared.document_processing.document_instance.bloc_splitter import (
    AncreInvalideError,
    classer,
    splitter,
)
from agents.shared.document_processing.document_instance.hierarchie_builder import (
    AMBIGU,
    ORPHELIN,
    Candidat,
    attribuer,
    titre_sans_numero,
)
from agents.shared.document_processing.document_instance.instance import (
    BLOQUANT_AUCUN_SIGNET,
    BLOQUANT_AUCUNE_ANCRE,
    BLOQUANT_PAS_UN_PDF,
    MOTIFS_BLOQUANTS,
    InstanceDocument,
)
from agents.shared.document_processing.document_instance.pdf_text_extractor import (
    AncresPdf,
    ExtractionPdf,
    ExtractionPdfError,
    canoniser,
    est_recherchable,
    extraire,
)

__all__ = [
    "AMBIGU",
    "ANOMALIE_ORDRE_INCOHERENT",
    "ANOMALIE_TITRE_ABSENT",
    "ANOMALIE_TITRE_DUPLIQUE",
    "BLOQUANT_AUCUN_SIGNET",
    "BLOQUANT_AUCUNE_ANCRE",
    "BLOQUANT_PAS_UN_PDF",
    "MOTIFS_BLOQUANTS",
    "ORPHELIN",
    "TYPE_ARTICLE",
    "TYPE_CLAUSE",
    "TYPE_PREAMBULE",
    "TYPE_SECTION",
    "AncreInvalideError",
    "AncresPdf",
    "BlocAudit",
    "Candidat",
    "ExtractionPdf",
    "ExtractionPdfError",
    "InstanceDocument",
    "attribuer",
    "canoniser",
    "classer",
    "decouper",
    "est_recherchable",
    "extraire",
    "splitter",
    "titre_sans_numero",
]


def decouper(pdf: bytes) -> list[BlocAudit]:
    """Raccourci des deux etapes sans base : octets du PDF -> blocs.

    A utiliser pour un test, un diagnostic, ou un document dont on ne veut
    encore aucun `code_section` (le frontend ne peut pas cibler le bloc tant que
    `hierarchie_builder` n'a pas passe).
    """
    return splitter(extraire(pdf))
