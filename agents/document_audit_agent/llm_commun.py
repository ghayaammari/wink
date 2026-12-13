"""Ce que partagent les contrôles LLM de l'audit : LEG (C-01) et INT-3 (C-11).

Même rôle que `compareurs.py` pour les contrôles déterministes : un contrat
commun, aucune logique métier. Ni la complétude légale ni la détection de
contradictions n'apparaissent ici — sinon ce module connaîtrait les détails de
chaque contrôle, l'inverse d'une responsabilité claire.

## Ce que ce module contient

1. le **schéma de sortie** commun (`JugementLLM`) et sa validation stricte ;
2. les **garde-fous de prompt** communs (`GARDE_FOUS`) ;
3. un **appel JSON** testable (`appeler_json`) : le client LLM est *injecté*,
   jamais importé ici — un contrôle se teste donc avec un faux client, sans
   réseau ni clé, comme les contrôles déterministes se testent sans base ;
4. la **clé de cache** (`cle_cache`), formule unique pour les deux contrôles :
   `sha256(document_version_id | identifiant | version_prompt)` (1-P.1 :
   auditer deux fois le même document donne le même rapport).

## Ce qu'il ne contient pas

Le client Groq réel et la table de cache : ils dépendent de la config et de la
base, donc de la couche qui lance le job asynchrone. L'agent ne lit jamais la
base (cf. `document_audit_agent.py`).

## Pourquoi la validation est stricte

Une réponse LLM mal formée ne doit pas devenir une anomalie à moitié vraie.
Une gravité inventée (« critique ») ou un message vide lève
`ReponseLLMInvalide` ; l'appelant décide de réessayer ou de déclarer le
contrôle `non_effectue` — jamais de deviner.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Callable, Protocol

from agents.document_audit_agent.anomalie import (
    CONFIANCE_FAIBLE,
    CONFIANCES,
    GRAVITES,
)
from agents.document_audit_agent.compareurs import normaliser

VERSION_PROMPT_COMMUN = "1"
"""Monte quand `GARDE_FOUS` ou le schéma changent. Entre dans la clé de cache :
un garde-fou modifié invalide les jugements mis en cache."""

GARDE_FOUS = """\
Règles impératives :
- N'invente rien en dehors du texte fourni. Cite ce que le texte dit, pas ce que \
tu supposes qu'il devrait dire.
- Si tu n'es pas sûr, ne signale pas. Une liste vide est une réponse valide et \
attendue quand il n'y a rien à signaler.
- Tu proposes, tu ne conclus pas : aucun verdict sur la validité juridique du \
document.
- Réponds uniquement par un objet JSON valide, sans texte autour."""

CHAMPS_JUGEMENT = ("message_court", "message", "gravite", "confiance", "incertitude")

CARACTERES_CITATION_MIN = 15
"""Une citation plus courte (« la durée ») ne prouve rien : elle se retrouve dans
n'importe quel passage. Mesuré en caractères *sans espaces* parce que le texte
extrait des PDF contient des mots collés (« sous réservedes ») : compter des mots
serait faux."""

AppelLLM = Callable[[str, str], str]
"""`(prompt_systeme, prompt_utilisateur) -> texte brut de la réponse`."""


class CacheJugements(Protocol):
    """Cache clé → texte JSON de la réponse. Implémenté par le backend (table
    dédiée) ; `CacheMemoire` suffit aux tests et à un audit isolé."""

    def get(self, cle: str) -> str | None: ...

    def set(self, cle: str, valeur: str) -> None: ...


class CacheMemoire:
    def __init__(self) -> None:
        self._donnees: dict[str, str] = {}

    def get(self, cle: str) -> str | None:
        return self._donnees.get(cle)

    def set(self, cle: str, valeur: str) -> None:
        self._donnees[cle] = valeur


class ReponseLLMInvalide(ValueError):
    """La réponse du modèle n'est pas exploitable (JSON ou schéma)."""


@dataclass(frozen=True)
class JugementLLM:
    """Sortie commune d'un jugement LLM, avant d'en faire une `Anomalie`."""

    message_court: str
    message: str
    gravite: str
    confiance: str = CONFIANCE_FAIBLE
    incertitude: str | None = None


def compacter(texte: str) -> str:
    """Forme de comparaison d'une citation : normalisée (casse, accents,
    ponctuation) puis SANS espaces — le texte d'un PDF porte des mots collés que le
    modèle remet d'instinct en place en recopiant."""
    return normaliser(texte).replace(" ", "")


def citation_retrouvee(citation: object, textes: list[str]) -> bool:
    """La citation du modèle figure-t-elle vraiment dans l'un de ces textes ?

    Le code décide, pas le modèle : un constat sans citation retrouvée n'est pas
    accepté. Trop courte (`CARACTERES_CITATION_MIN`) ou absente : refusée. Limite
    connue : une phrase réelle mais hors sujet passe quand même."""
    if not isinstance(citation, str):
        return False
    voulue = compacter(citation)
    if len(voulue) < CARACTERES_CITATION_MIN:
        return False
    return any(voulue in compacter(t or "") for t in textes)


def construire_prompt_systeme(role: str) -> str:
    """Le rôle propre au contrôle, suivi des garde-fous communs."""
    return f"{role.strip()}\n\n{GARDE_FOUS}"


_RE_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def extraire_json(texte: str | None):
    """Le JSON d'une réponse, balises ```json comprises. Lève sinon."""
    if not texte or not texte.strip():
        raise ReponseLLMInvalide("réponse vide")
    nettoye = _RE_FENCE.sub("", texte.strip()).strip()
    try:
        return json.loads(nettoye)
    except json.JSONDecodeError as exc:
        raise ReponseLLMInvalide(f"JSON invalide : {exc.msg}") from exc


def lire_jugement(brut: object, *, confiance_defaut: str = CONFIANCE_FAIBLE) -> JugementLLM:
    """Valide un objet du modèle contre le schéma commun."""
    if not isinstance(brut, dict):
        raise ReponseLLMInvalide(f"objet attendu, reçu {type(brut).__name__}")
    message = str(brut.get("message") or "").strip()
    court = str(brut.get("message_court") or "").strip()
    if not message or not court:
        raise ReponseLLMInvalide("message et message_court sont obligatoires")
    gravite = brut.get("gravite")
    if gravite not in GRAVITES:
        raise ReponseLLMInvalide(f"gravité inconnue : {gravite!r}")
    confiance = brut.get("confiance", confiance_defaut)
    if confiance not in CONFIANCES:
        raise ReponseLLMInvalide(f"confiance inconnue : {confiance!r}")
    incertitude = brut.get("incertitude")
    incertitude = str(incertitude).strip() if incertitude else None
    return JugementLLM(court, message, gravite, confiance, incertitude or None)


def appeler_json(appel: AppelLLM, systeme: str, utilisateur: str, *, tentatives: int = 2):
    """Appelle le modèle et rend le JSON décodé.

    Réessaie UNE fois par défaut sur une réponse non décodable (le modèle n'est
    pas déterministe) ; l'erreur finale remonte. Les erreurs réseau/limite de
    débit ne sont PAS gérées ici : elles relèvent du client injecté.
    """
    derniere: ReponseLLMInvalide | None = None
    for _ in range(max(1, tentatives)):
        try:
            return extraire_json(appel(systeme, utilisateur))
        except ReponseLLMInvalide as exc:
            derniere = exc
    assert derniere is not None
    raise derniere


def appeler_json_cache(
    appel: AppelLLM,
    cache: CacheJugements | None,
    cle: str,
    systeme: str,
    utilisateur: str,
):
    """`appeler_json` précédé d'une lecture du cache et suivi de son écriture.

    On ne met en cache qu'une réponse **décodée avec succès** : mettre en cache
    une réponse invalide figerait l'erreur pour tous les audits suivants.
    """
    if cache is not None:
        en_cache = cache.get(cle)
        if en_cache is not None:
            try:
                return json.loads(en_cache)
            except json.JSONDecodeError:
                pass  # entrée corrompue : on recalcule et on réécrit
    resultat = appeler_json(appel, systeme, utilisateur)
    if cache is not None:
        cache.set(cle, json.dumps(resultat, ensure_ascii=False))
    return resultat


def cle_cache(document_version_id: str, identifiant: str, version_prompt: str) -> str:
    """`sha256(document_version_id | identifiant | version_prompt)`.

    `identifiant` : un lot (LEG), une obligation (LEG, jugement de gravité) ou
    `"document"` (INT-3). `version_prompt` est celui du contrôle appelant, qui
    doit inclure `VERSION_PROMPT_COMMUN`.
    """
    brut = f"{document_version_id}|{identifiant}|{version_prompt}"
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()


def cle_cache_globale(identifiant: str, version_prompt: str) -> str:
    """`sha256("global" | identifiant | version_prompt)` : une clé SANS document.

    Pour un résultat qui ne dépend d'aucun document (4.B : l'explication générique
    d'un `code` d'anomalie est la même pour tous). Le préfixe `global` ne peut pas
    entrer en collision avec `cle_cache` : un `document_version_id` est un UUID.
    """
    brut = f"global|{identifiant}|{version_prompt}"
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()
