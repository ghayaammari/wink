"""Une instance de document : le PDF fige, decoupe et rattache au gabarit.

C'est le resultat de la phase 1. Cette structure est partagee par l'audit et
par l'agent d'explication : les deux partent du meme decoupage, donc ne peuvent
pas decrire deux documents differents.

Elle ne contient que ce qui vient du **PDF** et du **gabarit**. Aucune session
de redaction n'est lue -- voir `hierarchie_builder` pour pourquoi (le rejeu du
moteur ne redonne pas le document). Ce qui vient des **valeurs figees** et du
**profil** sera ajoute par la phase 2, dans un conteneur distinct.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from agents.shared.document_processing.document_instance.bloc import (
    TYPE_ARTICLE,
    TYPE_CLAUSE,
    TYPE_PREAMBULE,
    TYPE_SECTION,
    BlocAudit,
)
from agents.shared.document_processing.document_instance.hierarchie_builder import AMBIGU, ORPHELIN

# Motifs de non-analytabilite. Un document qui en porte un n'est pas casse : il
# est hors perimetre, et le rapport doit le DIRE plutot que de rendre un
# resultat partiel qui aurait l'air complet.
BLOQUANT_PDF_ILLISIBLE = "pdf_illisible"
BLOQUANT_PAS_UN_PDF = "pas_un_pdf"
BLOQUANT_AUCUN_SIGNET = "aucun_signet"
BLOQUANT_AUCUNE_ANCRE = "aucune_ancre_localisee"

MOTIFS_BLOQUANTS = {
    BLOQUANT_PDF_ILLISIBLE,
    BLOQUANT_PAS_UN_PDF,
    BLOQUANT_AUCUN_SIGNET,
    BLOQUANT_AUCUNE_ANCRE,
}


@dataclass
class InstanceDocument:
    document_id: str
    document_version_id: str
    document_type: str
    version_number: int | None
    original_filename: str | None
    blocs: list[BlocAudit] = field(default_factory=list)
    nb_pages: int = 0
    nb_caracteres: int = 0
    pages: list[str] = field(default_factory=list)
    """Le texte de chaque page (index 0 = page 1), tel qu'extrait du PDF. Sert à dire
    SUR QUELLE PAGE se trouve une phrase : un bloc peut s'étendre sur plusieurs pages,
    `BlocAudit.page_debut` n'est que la page de son titre."""
    bloquant: str | None = None
    message_bloquant: str | None = None

    # -------------------------------------------------------------- etat

    @property
    def analysable(self) -> bool:
        return self.bloquant is None

    @property
    def cliquables(self) -> list[BlocAudit]:
        return [b for b in self.blocs if b.cliquable]

    @property
    def introuvables(self) -> list[BlocAudit]:
        return [b for b in self.blocs if not b.trouve_dans_pdf]

    @property
    def ambigus(self) -> list[BlocAudit]:
        return [b for b in self.blocs if any(n.startswith(f"({AMBIGU}") for n in b.notes)]

    @property
    def orphelins(self) -> list[BlocAudit]:
        return [b for b in self.blocs if any(n.startswith(f"({ORPHELIN}") for n in b.notes)]

    def par_type(self, type_bloc: str) -> list[BlocAudit]:
        return [b for b in self.blocs if b.type_bloc == type_bloc]

    def couverture(self) -> dict[str, int]:
        return {
            "blocs": len(self.blocs),
            "pages": self.nb_pages,
            "caracteres": self.nb_caracteres,
            "cliquables": len(self.cliquables),
            "preambule": len(self.par_type(TYPE_PREAMBULE)),
            "articles": len(self.par_type(TYPE_ARTICLE)),
            "clauses": len(self.par_type(TYPE_CLAUSE)),
            "sections": len(self.par_type(TYPE_SECTION)),
            "introuvables": len(self.introuvables),
            "ambigus": len(self.ambigus),
            "orphelins": len(self.orphelins),
        }

    def resume(self) -> str:
        c = self.couverture()
        if not self.analysable:
            return (
                f"{self.document_type} v{self.version_number} -- NON ANALYSABLE "
                f"({self.bloquant}) : {self.message_bloquant}"
            )
        return (
            f"{self.document_type} v{self.version_number} -- {c['blocs']} blocs, "
            f"{c['pages']} pages, {c['cliquables']} cliquables "
            f"({c['articles']} articles, {c['clauses']} clauses, {c['sections']} sections), "
            f"{c['introuvables']} introuvables, {c['ambigus']} ambigus, {c['orphelins']} orphelins"
        )
