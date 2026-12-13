"""Un bloc du document, tel que lu dans le PDF.

Le découpage (`bloc_splitter`) travaille sur le PDF seul : il sait *qu'il y a
un bloc ici*, *ce qu'il dit* et *à quelle page*, mais pas *quel `code_section`
du gabarit il correspond* — cette information n'est pas dans le PDF. Elle est
ajoutée plus tard par `hierarchie_builder`, qui croise avec `document_templates`
et les réponses de la session.

D'où `code_section: str | None`. Tant qu'il est `None`, le bloc n'est pas
cliquable depuis le frontend ; il ne l'est plus dès que le croisement est fait.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Type d'un bloc, déduit de son libellé (et affiné par `hierarchie_builder`).
TYPE_PREAMBULE = "preambule"   # ce qui précède la première ancre (titre, société, forme)
TYPE_ARTICLE = "article"       # « Article 7 – Capital social »
TYPE_CLAUSE = "clause"         # « 2.1 Cessions libres » (numérotée, pacte)
TYPE_SECTION = "section"       # bloc titré non numéroté (« Préambule », « Clause d'agrément »)

# Anomalies de découpage. Aucune n'est bloquante : elles sont REPORTÉES, jamais
# corrigées en silence (constat-pdf-reel.md, règle 2).
ANOMALIE_TITRE_ABSENT = "titre_absent"           # libellé introuvable après le curseur
ANOMALIE_TITRE_DUPLIQUE = "titre_duplique"       # même libellé émis 2 fois par le rendu
ANOMALIE_ORDRE_INCOHERENT = "ordre_incoherent"   # position <= position précédente


@dataclass
class BlocAudit:
    """Un bloc du document, decoupe par position des titres dans le texte extrait.

    `texte` contient le **titre du bloc** suivi de son corps : c'est
    exactement ce que le PDF imprime, dans l'ordre. C'est deliberé -- les
    controles de l'audit comparent ce que l'entrepreneur lit, pas une
    reconstruction. `titre` est donc un raccourci d'index, pas une partition de
    `texte` ; un consumer qui veut le corps seul doit retirer la premiere ligne.
    """

    ordre: int
    libelle: str
    type_bloc: str
    titre: str
    texte: str
    page_debut: int | None
    trouve_dans_pdf: bool
    anomalie: str | None = None
    # Remplis par `hierarchie_builder` (besoin du gabarit, pas du PDF).
    code_section: str | None = None
    code_clause: str | None = None
    article_reference: str | None = None
    ordre_gabarit: float | None = None
    numero_affiche: str | None = None
    # Renseigné quand `anomalie == titre_duplique` : combien de fois le rendu a
    # imprimé ce libellé. Le pacte imprime « Article 1 » deux fois, avec deux
    # tirets différents (voir constat-pdf-reel.md § 3).
    occurrences_libelle: int = 1
    notes: list[str] = field(default_factory=list)

    @property
    def cliquable(self) -> bool:
        return self.code_section is not None or self.code_clause is not None

    def to_dict(self) -> dict:
        return {
            "ordre": self.ordre,
            "libelle": self.libelle,
            "type_bloc": self.type_bloc,
            "titre": self.titre,
            "texte": self.texte,
            "page_debut": self.page_debut,
            "trouve_dans_pdf": self.trouve_dans_pdf,
            "anomalie": self.anomalie,
            "code_section": self.code_section,
            "code_clause": self.code_clause,
            "article_reference": self.article_reference,
            "ordre_gabarit": self.ordre_gabarit,
            "numero_affiche": self.numero_affiche,
            "occurrences_libelle": self.occurrences_libelle,
            "notes": list(self.notes),
        }
