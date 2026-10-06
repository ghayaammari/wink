"""Progression persistée d'une analyse (service 1.1.17).

Une seule responsabilité : tenir à jour `etapes`, `mis_a_jour_le` et `en_pause_jusqua`
sur la ligne `document_audits`, pour que l'écran (qui interroge le serveur) sache où en
est une analyse, même si l'utilisateur a quitté la page et revient.

## Ce que ce module ne fait pas

- Il ne décide d'aucune anomalie et ne change jamais le `statut` du rapport : « terminé »
  pour une étape veut dire *elle a eu lieu*, jamais « le document est bon ».
- Il ne connaît pas Groq : la pause lui est signalée par un simple rappel (`attente`).
- Il n'écrit pas les anomalies lui-même : il reçoit la fonction qui le fait
  (`ecrire_anomalies`), pour ne pas dépendre de `document_audit_service` (import circulaire).

## Pourquoi un commit après chaque lot

Sans lui, le 2ᵉ temps n'écrit qu'à la fin : l'écran verrait « en cours » pendant des
minutes puis tout d'un coup. Avec lui, chaque contrôle LLM terminé rend ses anomalies
visibles, et le signe de vie (`mis_a_jour_le`) dit que le travail avance.

## Étapes

`lecture` → `controles_rapides` → un contrôle LLM par étape (C-01, C-11…) → `explications`
(seulement s'il y a des contrôles LLM). Un type de document sans contrôle LLM n'a donc que
deux étapes : aucune étape fantôme.
"""
from __future__ import annotations

import copy
import logging
from datetime import datetime, timedelta, timezone
from typing import Callable

from sqlalchemy.orm import Session

from agents.document_audit_agent.anomalie import Anomalie
from agents.document_audit_agent.document_audit_agent import controles_llm
from agents.document_audit_agent.rapport import PERIMETRE_NON_EFFECTUE, RapportAudit
from backend.entrepreneur.models.document_audit import DocumentAudit

logger = logging.getLogger(__name__)

ETAPE_EN_ATTENTE = "en_attente"
ETAPE_EN_COURS = "en_cours"
ETAPE_EN_PAUSE = "en_pause"
ETAPE_TERMINEE = "termine"
ETAPE_ECHEC = "echec"
ETAPES_FINIES = (ETAPE_TERMINEE, ETAPE_ECHEC)
ETAPES_NON_FINIES = (ETAPE_EN_ATTENTE, ETAPE_EN_COURS, ETAPE_EN_PAUSE)

CODE_LECTURE = "lecture"
CODE_RAPIDES = "controles_rapides"
CODE_EXPLICATIONS = "explications"

LIBELLES_ETAPES = {
    CODE_LECTURE: "Lecture du document",
    CODE_RAPIDES: "Cohérence avec votre projet et dans le document",
    CODE_EXPLICATIONS: "Explications en mots simples",
    # Contrôles LLM : les mots de l'utilisateur, pas les libellés techniques du contrôle.
    "C-01": "Mentions légalement requises",
    "C-11": "Contradictions entre clauses",
}


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


def _etape(code: str, libelle: str, statut: str = ETAPE_EN_ATTENTE, debut: str | None = None) -> dict:
    return {
        "code": code,
        "libelle": libelle,
        "statut": statut,
        "fait": None,
        "total": None,
        "nb_anomalies": None,
        "debut": debut,
        "fin": None,
    }


def etapes_initiales(document_type: str, maintenant: datetime | None = None) -> list[dict]:
    """Les étapes d'une analyse qui démarre : la lecture est déjà en cours, le reste attend."""
    debut = (maintenant or _maintenant()).isoformat()
    etapes = [
        _etape(CODE_LECTURE, LIBELLES_ETAPES[CODE_LECTURE], ETAPE_EN_COURS, debut),
        _etape(CODE_RAPIDES, LIBELLES_ETAPES[CODE_RAPIDES]),
    ]
    llm = controles_llm(document_type)
    for controle in llm:
        etapes.append(
            _etape(
                controle.CODE_CONTROLE,
                LIBELLES_ETAPES.get(controle.CODE_CONTROLE, controle.LIBELLE),
            )
        )
    if llm:
        etapes.append(_etape(CODE_EXPLICATIONS, LIBELLES_ETAPES[CODE_EXPLICATIONS]))
    return etapes


def resume(etapes: list[dict] | None) -> dict:
    """`{terminees, total, etape_en_cours}` pour la barre globale et le bouton du coffre-fort.

    Liste vide (ancien rapport, sans progression connue) : `total = 0`, pour que l'écran
    n'affiche pas « 0 sur 0 » mais rien."""
    etapes = etapes or []
    courante = next((e for e in etapes if e["statut"] in (ETAPE_EN_COURS, ETAPE_EN_PAUSE)), None)
    return {
        "terminees": sum(1 for e in etapes if e["statut"] in ETAPES_FINIES),
        "total": len(etapes),
        "etape_en_cours": courante["libelle"] if courante else None,
    }


def cloturer(rapport_db: DocumentAudit) -> None:
    """Ferme une analyse qui s'arrête sans avoir tout fait (erreur, interruption) : une
    étape non finie ne doit pas rester « en cours » pour toujours. Ne commit pas."""
    fin = _maintenant().isoformat()
    etapes = copy.deepcopy(rapport_db.etapes or [])
    for etape in etapes:
        if etape["statut"] in ETAPES_NON_FINIES:
            etape["statut"] = ETAPE_ECHEC
            etape["fin"] = fin
    rapport_db.etapes = etapes
    rapport_db.en_pause_jusqua = None


class SuiviProgression:
    """Implémente `agents.document_audit_agent.suivi.SuiviAudit` : écrit l'avancement en
    base, un commit à chaque évènement. Une erreur d'écriture est journalisée, jamais
    propagée : la progression ne doit pas faire échouer l'analyse."""

    def __init__(
        self,
        db: Session,
        rapport_db: DocumentAudit,
        ecrire_anomalies: Callable[[list[Anomalie]], None],
    ) -> None:
        self._db = db
        self._rapport_db = rapport_db
        self._ecrire_anomalies = ecrire_anomalies
        self._courante: str | None = None
        self._ecrites: set[int] = set()

    # ------------------------------------------------------------ lecture / 1er temps

    def lecture_terminee(self) -> None:
        self._changer(CODE_LECTURE, statut=ETAPE_TERMINEE, fin=_maintenant().isoformat())

    def controles_rapides_termines(self, nb_anomalies: int) -> None:
        """Fin du 1er temps. Ne commit pas : l'appelant commit avec les anomalies rapides."""
        self._changer(
            CODE_RAPIDES, statut=ETAPE_TERMINEE, nb_anomalies=nb_anomalies,
            fin=_maintenant().isoformat(), commit=False,
        )

    # --------------------------------------------------------------- 2e temps (agent)

    def controle_demarre(self, code_controle: str) -> None:
        self._courante = code_controle
        self._changer(code_controle, statut=ETAPE_EN_COURS, debut=_maintenant().isoformat())

    def avancement(self, code_controle: str, fait: int, total: int) -> None:
        self._rapport_db.en_pause_jusqua = None  # un lot vient d'aboutir : la pause est finie
        self._changer(code_controle, statut=ETAPE_EN_COURS, fait=fait, total=total)

    def controle_termine(self, code_controle: str, rapport: RapportAudit, trouves: list[Anomalie]) -> None:
        perimetre = rapport.perimetre[-1]
        self._rapport_db.en_pause_jusqua = None
        self._rapport_db.perimetre = [*(self._rapport_db.perimetre or []), perimetre.to_dict()]
        self._rapport_db.compteurs = rapport.compteurs()
        self._ecrire_anomalies(trouves)
        non_effectue = perimetre.statut == PERIMETRE_NON_EFFECTUE
        ecrit = self._changer(
            code_controle,
            statut=ETAPE_ECHEC if non_effectue else ETAPE_TERMINEE,
            nb_anomalies=None if non_effectue else len(trouves),
            fin=_maintenant().isoformat(),
        )
        if ecrit:
            # Seulement si le commit a abouti : sinon `_valider` a fait un rollback, les
            # anomalies ne sont PAS en base et la clôture finale doit les écrire.
            self._ecrites.update(id(a) for a in trouves)

    def explications_demarrees(self) -> None:
        self._courante = CODE_EXPLICATIONS
        self._changer(CODE_EXPLICATIONS, statut=ETAPE_EN_COURS, debut=_maintenant().isoformat())

    def explications_terminees(self) -> None:
        self._changer(CODE_EXPLICATIONS, statut=ETAPE_TERMINEE, fin=_maintenant().isoformat())

    # ------------------------------------------------------------------------ pause

    def attente(self, secondes: float) -> None:
        """Rappel du service LLM : `secondes > 0` = toutes les clés sont en pause, reprise
        dans `secondes` ; `0` = la pause est finie."""
        if secondes > 0:
            self._rapport_db.en_pause_jusqua = _maintenant() + timedelta(seconds=secondes)
            if self._courante:
                self._changer(self._courante, statut=ETAPE_EN_PAUSE)
                return
        else:
            self._rapport_db.en_pause_jusqua = None
            if self._courante:
                self._changer(self._courante, statut=ETAPE_EN_COURS)
                return
        self._valider()

    # ---------------------------------------------------------------------- interne

    def deja_ecrite(self, anomalie: Anomalie) -> bool:
        """Cette anomalie est déjà en base (écrite à la fin de son contrôle) ?"""
        return id(anomalie) in self._ecrites

    def _changer(self, code: str, commit: bool = True, **champs) -> bool:
        """Met à jour une étape. Renvoie `False` si le commit demandé a échoué."""
        etapes = copy.deepcopy(self._rapport_db.etapes or [])
        for etape in etapes:
            if etape["code"] == code:
                etape.update(champs)
                break
        self._rapport_db.etapes = etapes
        self._rapport_db.mis_a_jour_le = _maintenant()
        return self._valider() if commit else True

    def _valider(self) -> bool:
        try:
            self._db.commit()
            return True
        except Exception:  # noqa: BLE001
            logger.exception("Progression d'audit : ecriture impossible (l'analyse continue)")
            self._db.rollback()
            return False
