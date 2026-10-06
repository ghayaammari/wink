"""C-01 — Les mentions légalement requises existent-elles dans le document ?

Famille **LEG**, statuts uniquement (jamais le pacte), exécution LLM.

## Ce que ce contrôle compare

Les lignes de `obligations_documentaire` (le référentiel légal externe, chargé
dans `contexte.obligations`) au **texte imprimé** du document. Différent de
`coherence_sections` : celui-ci vérifie qu'une section imprimée n'est pas vide ;
C-01 vérifie qu'une mention requise existe *quelque part*, imprimée ou non.

## Traitement par lots, pas une boucle obligation × article

Un statuts compte ~16 articles et ~20 obligations. Un prompt unique risque le
plafond de jetons par minute et perd des obligations en route ; une boucle
obligation × article ferait ~320 appels (anti-pattern de débit, l'équivalent
d'un N+1). Le contrôle fait donc :

1. des **lots de 5 articles** — 1 appel par lot, toutes les obligations en
   entrée, la réponse dit lesquelles le lot couvre ;
2. une **agrégation** : une obligation est respectée si au moins un lot la couvre ;
3. **1 appel final**, restreint aux obligations restées sans couverture, pour la
   gravité et la justification (jamais pré-écrites : c'est un jugement).

Soit `nombre_de_lots` appels, plus 1 s'il manque quelque chose.

## Reproductibilité (1-P.1)

Chaque réponse est mise en cache (`llm_commun.cle_cache`). Auditer deux fois le
même document relit le cache : même rapport, zéro appel au 2ᵉ audit.

## Citation obligatoire, vérifiée par le code

Un modèle qui dit « couverte » peut se tromper (ou inventer). Il doit donc
recopier la phrase de l'article qui traite l'obligation ; le code vérifie qu'elle
figure bien dans le texte (`citation_verifiee`). Sans citation retrouvée, le lot
ne compte pas comme couvrant : l'obligation reste « non retrouvée » (confiance
plafonnée, doute dit). Limite : une phrase réelle mais hors sujet passe quand même ;
et un modèle qui ne cite pas alors que la clause existe produit un faux positif
(accepté : mieux vaut « à vérifier » qu'un faux « couvert »).

## Ce que le contrôle ne fait pas

- Il ne conclut pas que le document est conforme : une obligation couverte est
  simplement « trouvée dans le texte fourni ».
- Il ne s'exécute pas sans obligations chargées ni sans client LLM : il le dit
  par `note_perimetre`, parce qu'un « 0 anomalie » sans rien avoir comparé se
  lirait comme « tout est en ordre ».
- Une erreur du modèle (JSON invalide après nouvel essai) **remonte** : le
  runner déclare alors le contrôle `non_effectué`, au lieu d'en tirer des
  anomalies à moitié vraies.

## Dette technique assumée

Le texte d'un article est envoyé tel quel au modèle, sans plafond de taille.
Un article démesuré pourrait dépasser le contexte du modèle ; à surveiller sur
des documents réels.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from agents.document_audit_agent.anomalie import (
    CIBLE_DOCUMENT,
    CONFIANCE_FAIBLE,
    CONFIANCE_HAUTE,
    CONFIANCE_MOYENNE,
    FAMILLE_LEG,
    QUI_ENTREPRENEUR,
    SOURCE_LLM,
    Anomalie,
)
from agents.document_audit_agent.contexte_audit import ContexteAudit
from agents.document_audit_agent.llm_commun import (
    CARACTERES_CITATION_MIN,
    VERSION_PROMPT_COMMUN,
    ReponseLLMInvalide,
    appeler_json_cache,
    citation_retrouvee,
    cle_cache,
    construire_prompt_systeme,
    lire_jugement,
)

NOM = "completude_obligations"
LIBELLE = "Mentions légalement requises"
CODE_CONTROLE = "C-01"

TAILLE_LOT = 5
PLAFOND_CONFIANCE = CONFIANCE_MOYENNE
"""Spec 5.1 : LEG n'a jamais `confiance='haute'`. Une absence « non retrouvée »
est un jugement de modèle sur un texte, jamais une garantie : le modèle peut ne
pas avoir vu la clause, ou elle peut figurer dans un acte séparé. Plafonné ici,
pas seulement demandé dans le prompt — un prompt n'est pas une garantie."""
VERSION_PROMPT = f"c01-{VERSION_PROMPT_COMMUN}.2"
"""Monte à chaque modification des prompts ci-dessous : invalide le cache."""

_ROLE_LOT = (
    "Tu vérifies, pour des statuts de société, si des mentions légalement requises "
    "sont traitées dans les articles fournis. Pour CHAQUE obligation de la liste, "
    "dis si au moins un des articles fournis la traite (couverte), et lequel "
    "(code_section). « Traite » veut dire que l'article FIXE le contenu demandé "
    "(par exemple la durée elle-même), pas qu'il y fait allusion en passant. Pour "
    "chaque obligation couverte, tu DOIS recopier MOT POUR MOT, sans rien modifier, "
    "la phrase de cet article qui la traite (citation). Sans citation exacte, "
    "réponds couverte=false. Une obligation non traitée dans CES articles n'est pas "
    "une faute : elle peut l'être dans un autre lot. "
    'Réponds par {"obligations": [{"id": <int>, "couverte": <bool>, '
    '"code_section": <str ou null>, "citation": <str ou null>}]}.'
)
_ROLE_GRAVITE = (
    "Des obligations n'ont été retrouvées dans aucun article des statuts. Pour "
    "CHACUNE, rédige un constat à l'attention d'un entrepreneur non juriste : "
    "message_court (8 mots maximum), message (3 phrases maximum, sans conclure sur "
    "la validité du document), gravite (bloquant, important ou mineur), confiance "
    "(haute, moyenne ou faible) et incertitude (ce qui pourrait expliquer l'absence). "
    'Réponds par {"jugements": [{"id": <int>, "message_court": ..., "message": ..., '
    '"gravite": ..., "confiance": ..., "incertitude": ...}]}.'
)


def note_perimetre(contexte: ContexteAudit) -> str | None:
    """Ce que le contrôle n'a pas pu faire, dit au lieu de passer pour « rien »."""
    if contexte.document_type != "statuts":
        return None
    if not contexte.obligations:
        return (
            "Aucune obligation légale chargée pour ce type de document : la "
            "complétude des mentions requises n'a pas été vérifiée."
        )
    if contexte.appel_llm is None:
        return (
            "Aucun modèle de langage disponible pour ce contrôle : la complétude "
            "des mentions requises n'a pas été vérifiée."
        )
    return None


def _lots(contexte: ContexteAudit) -> list[list]:
    blocs = [b for b in contexte.blocs if (b.texte or "").strip()]
    return [blocs[i:i + TAILLE_LOT] for i in range(0, len(blocs), TAILLE_LOT)]


def _empreinte_obligations(obligations: list[dict]) -> str:
    brut = "|".join(o["obligation"] for o in obligations)
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()[:12]


def _obligations_pour_prompt(obligations: list[dict], indices: list[int]) -> list[dict]:
    return [
        {
            "id": i,
            "obligation": obligations[i]["obligation"],
            "base_legale": obligations[i]["base_legale"],
        }
        for i in indices
    ]


def citation_verifiee(citation: object, code_section: object, lot: list) -> bool:
    """La citation du modèle existe-t-elle vraiment dans l'article cité ?

    Le code décide, pas le modèle : « couverte » sans citation retrouvée dans le
    texte est refusé. Comparaison normalisée (casse, accents, ponctuation,
    espaces), comme pour les extraits de sources légales, puis **sans aucun
    espace** : le texte extrait d'un PDF porte des mots collés (« sous réservedes »)
    que le modèle remet d'instinct en place en recopiant. Si `code_section` ne
    désigne aucun article du lot, on cherche dans tout le lot : le modèle peut se
    tromper d'identifiant sans se tromper de phrase."""
    cites = [b for b in lot if b.code_section == code_section] or lot
    return citation_retrouvee(citation, [b.texte or "" for b in cites])


def _lire_lot(brut: object, ids_valides: set[int], lot: list) -> tuple[dict, dict]:
    """`(acceptees, refusees)`, chacun `{id: (code_section, citation)}`.

    `acceptees` : couverte déclarée ET citation retrouvée dans le texte.
    `refusees` : couverte déclarée mais citation absente ou introuvable — gardées
    pour le diagnostic (un « absent » vient-il du modèle ou de la vérification ?)."""
    if not isinstance(brut, dict) or not isinstance(brut.get("obligations"), list):
        raise ReponseLLMInvalide("réponse de lot : clé 'obligations' absente")
    acceptees: dict[int, tuple] = {}
    refusees: dict[int, tuple] = {}
    for entree in brut["obligations"]:
        if not isinstance(entree, dict) or entree.get("id") not in ids_valides:
            continue  # id inventé par le modèle : ignoré, jamais interprété
        if entree.get("couverte") is not True:
            continue
        section, citation = entree.get("code_section"), entree.get("citation")
        if citation_verifiee(citation, section, lot):
            acceptees[entree["id"]] = (section, citation)
        else:
            refusees[entree["id"]] = (section, citation if isinstance(citation, str) else None)
    return acceptees, refusees


@dataclass
class ResultatCouverture:
    """Ce que le modèle a jugé, avec la preuve. Sert au contrôle et à la validation."""

    couvertes: dict[int, str | None] = field(default_factory=dict)
    """`{indice d'obligation: code_section}` — couverte avec citation vérifiée."""
    citations: dict[int, str] = field(default_factory=dict)
    """La citation acceptée pour chaque obligation couverte."""
    refusees: dict[int, list[tuple]] = field(default_factory=dict)
    """`{indice: [(code_section, citation)]}` : « couverte » dit par le modèle mais
    citation absente ou introuvable. Sans effet sur le rapport, utile au diagnostic."""


def evaluer_couverture(contexte: ContexteAudit) -> dict[int, str | None]:
    """`{indice d'obligation: code_section où elle est traitée}` (couvertes
    seulement). Version courte de `evaluer_couverture_detaillee`."""
    return evaluer_couverture_detaillee(contexte).couvertes


def evaluer_couverture_detaillee(contexte: ContexteAudit) -> ResultatCouverture:
    """Étapes 1 et 2 ; l'étape 3 (gravité) ne s'applique qu'aux obligations absentes
    de `couvertes`. Public pour que la validation sur documents réels puisse montrer
    ce que le modèle a jugé couvert (et sa citation), et ce qu'il a affirmé sans
    pouvoir le prouver, pas seulement ce qui est signalé manquant."""
    obligations = contexte.obligations
    tous = list(range(len(obligations)))
    empreinte = _empreinte_obligations(obligations)
    systeme_lot = construire_prompt_systeme(_ROLE_LOT)

    # ---- 1. un appel par lot ; 2. agrégation « couverte dans au moins un lot »
    resultat = ResultatCouverture()
    lots = _lots(contexte)
    for numero, lot in enumerate(lots, start=1):
        articles = [
            {"code_section": b.code_section, "titre": b.titre, "texte": b.texte} for b in lot
        ]
        utilisateur = json.dumps(
            {"articles": articles, "obligations": _obligations_pour_prompt(obligations, tous)},
            ensure_ascii=False,
        )
        ordres = f"{lot[0].ordre}-{lot[-1].ordre}"
        cle = cle_cache(contexte.document_version_id, f"lot:{ordres}:{empreinte}", VERSION_PROMPT)
        brut = appeler_json_cache(contexte.appel_llm, contexte.cache_llm, cle, systeme_lot, utilisateur)
        acceptees, refusees = _lire_lot(brut, set(tous), lot)
        for identifiant, (section, citation) in acceptees.items():
            if identifiant not in resultat.couvertes:
                resultat.couvertes[identifiant] = section
                resultat.citations[identifiant] = citation
        for identifiant, essai in refusees.items():
            resultat.refusees.setdefault(identifiant, []).append(essai)
        contexte.avancer(numero, len(lots))
    return resultat


def executer(contexte: ContexteAudit, precedents: list[Anomalie] | None = None) -> list[Anomalie]:
    if contexte.document_type != "statuts" or note_perimetre(contexte):
        return []

    obligations = contexte.obligations
    tous = list(range(len(obligations)))
    couvertes = evaluer_couverture(contexte)

    manquantes = [i for i in tous if i not in couvertes]
    if not manquantes:
        return []

    # ---- 3. un appel final, restreint aux obligations manquantes
    utilisateur = json.dumps(
        {"obligations_manquantes": _obligations_pour_prompt(obligations, manquantes)},
        ensure_ascii=False,
    )
    cle = cle_cache(
        contexte.document_version_id,
        f"gravite:{_empreinte_obligations([obligations[i] for i in manquantes])}",
        VERSION_PROMPT,
    )
    brut = appeler_json_cache(
        contexte.appel_llm, contexte.cache_llm, cle,
        construire_prompt_systeme(_ROLE_GRAVITE), utilisateur,
    )
    jugements = {}
    if isinstance(brut, dict) and isinstance(brut.get("jugements"), list):
        for entree in brut["jugements"]:
            if isinstance(entree, dict) and entree.get("id") in manquantes:
                try:
                    jugements[entree["id"]] = lire_jugement(entree)
                except ReponseLLMInvalide:
                    continue  # jugement inexploitable : repli ci-dessous, pas d'invention

    return [_anomalie(obligations[i], jugements.get(i)) for i in manquantes]


def _champ_obligation(obligation: dict) -> str:
    """Identifiant stable d'une obligation (empreinte de son texte), pour `Anomalie.champ`."""
    return "obligation:" + hashlib.sha256(obligation["obligation"].encode("utf-8")).hexdigest()[:12]


def _anomalie(obligation: dict, jugement) -> Anomalie:
    """Une anomalie LEG. Sans jugement exploitable du modèle, on signale quand
    même l'absence — la masquer serait pire — avec la gravité « important », une
    confiance faible et l'incertitude dite."""
    if jugement is not None:
        court, message, gravite = jugement.message_court, jugement.message, jugement.gravite
        confiance, incertitude = jugement.confiance, jugement.incertitude
        if confiance == CONFIANCE_HAUTE:
            confiance = PLAFOND_CONFIANCE
        if not incertitude:
            # `Anomalie.incoherences()` exige que le doute d'une source LLM soit dit.
            incertitude = (
                "Absence constatée par un modèle de langage sur le texte fourni : "
                "à vérifier dans le document."
            )
    else:
        court = "Mention requise non retrouvée"
        message = (
            f"Aucun article ne semble traiter : {obligation['obligation']}"
        )
        gravite = "important"  # repli : la table ne porte pas de gravité (spec, option B)
        confiance = CONFIANCE_FAIBLE
        incertitude = "Justification non obtenue du modèle : à vérifier dans le texte."
    return Anomalie(
        code="obligation_manquante",
        message_court=court,
        message=message,
        gravite=gravite,
        cible_type=CIBLE_DOCUMENT,
        # Une obligation manquante n'a ni cible ni champ imprimé. Sans `champ`, deux obligations
        # manquantes dans un même audit auraient la même clé `(audit_id, code, cible, champ)` en
        # base et la 2e écriture ferait échouer toute la 2e phase (vu le 2026-10-05). Une empreinte
        # du texte de l'obligation la distingue, et reste stable si l'ordre de la table change.
        champ=_champ_obligation(obligation),
        base_legale=obligation.get("base_legale"),
        qui_intervient=QUI_ENTREPRENEUR,
        code_controle=CODE_CONTROLE,
        famille=FAMILLE_LEG,
        source=SOURCE_LLM,
        confiance=confiance,
        incertitude=incertitude,
    )
