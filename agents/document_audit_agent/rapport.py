"""Le rapport d'audit : ce qui a ete verifie, et ce qui a ete trouve.

## Pourquoi il n'y a pas de `verdict`

Une version anterieure de la conception prevoyait un `verdict` (« document
exploitable ») et un `top 3`. Ils ont ete supprimes, et c'est la decision la
plus structurante du chantier.

Un verdict est une **conclusion que l'utilisateur ne peut pas verifier**. Il la
lira, il conclura que tout est bon, et **il cessera de chercher**. C'est le
risque dominant de l'exercice -- bien plus grave qu'une fausse alerte, qu'un
utilisateur verifie en deux minutes et continue de chercher.

`perimetre` le remplace, et il est verifiable : « 14 controles, 12 effectués,
2 non effectués (quotas LLM épuisés) ». L'utilisateur peut recompter, il peut
voir ce qui n'a pas ete verifie. C'est un constat, pas un jugement.

## Le perimetre est donc une donnee de premiere classe

Chaque controle y inscrit son outcome, y compris **l'echec** et l'**absence**.
Un controle rate ne devient jamais une absence silencieuse : il devient une
entree de perimetre `non_effectue`, et le rapport passe en `partiel`. Le
contrat est simple et non negociable : *ce qui n'a pas ete verifie doit etre
visible*.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from agents.document_audit_agent.anomalie import (
    GRAVITE_BLOQUANT,
    GRAVITE_IMPORTANT,
    GRAVITE_MINEUR,
    Anomalie,
)

# statut du RAPPORT (distinct du statut d'une anomalie)
RAPPORT_EN_COURS = "en_cours"
RAPPORT_TERMINE = "termine"
RAPPORT_PARTIEL = "partiel"     # au moins un controle non effectue
RAPPORT_ECHEC = "echec"         # rien n'a pu etre fait
RAPPORT_STATUTS = (RAPPORT_EN_COURS, RAPPORT_TERMINE, RAPPORT_PARTIEL, RAPPORT_ECHEC)

# statut d'un CONTROLE dans le perimetre
PERIMETRE_EFFECTUE = "effectue"
PERIMETRE_SANS_ANOMALIE = "sans_anomalie"
PERIMETRE_AVEC_ANOMALIES = "avec_anomalies"
PERIMETRE_NON_EFFECTUE = "non_effectue"     # quota LLM, panne, document absent
PERIMETRE_STATUTS = (
    PERIMETRE_EFFECTUE,
    PERIMETRE_SANS_ANOMALIE,
    PERIMETRE_AVEC_ANOMALIES,
    PERIMETRE_NON_EFFECTUE,
)


@dataclass
class Perimetre:
    """Ce qu'un controle a couvert. Une entree par controle, toujours."""

    code_controle: str
    libelle: str
    statut: str = PERIMETRE_EFFECTUE
    nb_anomalies: int = 0
    duree_ms: int = 0
    detail: str | None = None
    """Pourquoi le controle n'a pas ete effectue. `None` quand il l'a ete --
    l'absence de cette information est donc elle-meme un signal."""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class RapportAudit:
    document_version_id: str
    document_type: str
    statut: str = RAPPORT_EN_COURS
    perimetre: list[Perimetre] = field(default_factory=list)
    anomalies: list[Anomalie] = field(default_factory=list)
    analyse_le: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    duree_ms: int = 0

    # -- les compteurs sont CALCULES, jamais saisis --------------------
    # Un compteur ecrit a la main desynchronise de la liste, et le rapport
    # affiche alors un total faux : c'est exactement le faux silence qu'on
    # cherche a eviter.

    def compteurs(self) -> dict[str, int]:
        return {
            GRAVITE_BLOQUANT: sum(1 for a in self.anomalies if a.gravite == GRAVITE_BLOQUANT),
            GRAVITE_IMPORTANT: sum(1 for a in self.anomalies if a.gravite == GRAVITE_IMPORTANT),
            GRAVITE_MINEUR: sum(1 for a in self.anomalies if a.gravite == GRAVITE_MINEUR),
            "total": len(self.anomalies),
        }

    @property
    def controles_non_effectues(self) -> list[Perimetre]:
        return [p for p in self.perimetre if p.statut == PERIMETRE_NON_EFFECTUE]

    def finaliser(self) -> None:
        """Clot le rapport : `partiel` des qu'un controle n'a pas ete effectue,
        `echec` si rien n'a pu etre fait. Appelee une fois, apres le dernier
        controle -- jamais par un controle qui n'a pas lieu d'etre."""
        if self.statut == RAPPORT_ECHEC:
            return
        if self.controles_non_effectues:
            self.statut = RAPPORT_PARTIEL
        else:
            self.statut = RAPPORT_TERMINE

    def incoherences(self) -> list[str]:
        """Assertions sur le rapport lui-meme."""
        manquements: list[str] = []
        if self.statut not in RAPPORT_STATUTS:
            manquements.append(f"statut inconnu : {self.statut!r}")
        for anomalie in self.anomalies:
            manquements += [f"[{anomalie.code}] {m}" for m in anomalie.incoherences()]
        if not self.perimetre:
            manquements.append("perimetre vide : un rapport sans perimetre est muet")
        for entree in self.perimetre:
            if entree.statut not in PERIMETRE_STATUTS:
                manquements.append(
                    f"statut de perimetre inconnu : {entree.code_controle}={entree.statut!r}"
                )
            if entree.statut == PERIMETRE_NON_EFFECTUE and not entree.detail:
                manquements.append(
                    f"{entree.code_controle} non effectue sans detail : "
                    f"l'utilisateur ne peut pas comprendre l'absence"
                )
        if self.statut == RAPPORT_PARTIEL and not self.controles_non_effectues:
            manquements.append("statut 'partiel' alors qu'aucun controle n'a echoue")
        if self.statut == RAPPORT_TERMINE and self.controles_non_effectues:
            manquements.append("statut 'termine' alors qu'un controle n'a pas ete effectue")
        return manquements

    def to_dict(self) -> dict:
        return {
            "document_version_id": self.document_version_id,
            "document_type": self.document_type,
            "statut": self.statut,
            "perimetre": [
                {
                    "code_controle": p.code_controle,
                    "libelle": p.libelle,
                    "statut": p.statut,
                    "nb_anomalies": p.nb_anomalies,
                    "duree_ms": p.duree_ms,
                    "detail": p.detail,
                }
                for p in self.perimetre
            ],
            "compteurs": self.compteurs(),
            "anomalies": [a.to_dict() for a in self.anomalies],
            "analyse_le": self.analyse_le.isoformat(),
            "duree_ms": self.duree_ms,
        }
