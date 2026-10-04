"""C-03 — Le capital du document, la valeur figée et le profil.

## Les trois chiffres, et ce qu'on compare vraiment

| Source | Ce qu'elle dit | État |
|---|---|---|
| Le PDF imprimé | « 20000.00 euros » | figé à la génération |
| `document_generation_variable_values` | `20000` | figé à la génération |
| `project_legal_profiles.capital_social` | `25000` | **vivant** |

Deux comparaisons, et seulement deux — la troisième que j'avais écrite
d'abord était **fausse par conception**, et les documents réels l'ont montrée
immédiatement.

### 1. Valeur figée ≠ profil  ->  l'anomalie qui compte

Le profil a été modifié après la génération. C'est le cas le plus fréquent en
pratique, et c'est exactement ce qu'un audit doit voir : un document deposited
en 2026 sur la base d'un capital de 15 000 €, alors que le profil en dit 25 000.

### 2. Le capital est-il imprimé ?  ->  l'anomalie de cohérence interne

Ce qu'il faut vérifier, c'est que **la valeur figée se retrouve dans le texte
imprimé**, pas que chaque montant imprimé soit égal au capital.

J'avais d'abord écrit l'inverse — « tout montant du bloc doit valoir le
capital » — et le coffre-fort l'a refusé en 22 anomalies sur 2 documents : un
bloc d'apports contient le capital, les apports de chaque associé, le surplus,
la valeur nominale. Comparer chacun à 20 000 ne peut donner que du bruit.

La bonne question est **existentielle** : le document dit-il quelque part le
capital qu'il a enregistré ? Si oui, rien à signaler. Si non, le document ne
s'énonce pas sur son propre capital.

## Les placeholders ne sont pas des nombres illisibles

Un document généré avant la pré-validation porte le texte
`(montant du capital social non renseigné)` à la place du capital. Ce n'est pas
une valeur illisible, c'est **un capital jamais saisi** — un fait grave, qui
mérite son propre code et son propre message. Confondre les deux ferait
dire « illisible » là où il faut dire « jamais rempli ».

## Les variables sont suffixées quand elles sont par associé

`nombre_actions#1`, `nombre_actions#2`, `nombre_actions#3` : le suffixe
distingue la variable de chaque associé. Une recherche par nom exact la
manquerait — il faut donc accepter le suffixe, sans le confondre avec une autre
variable.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation

from agents.document_audit_agent.anomalie import (
    CONFIANCE_HAUTE,
    CIBLE_ARTICLE,
    CIBLE_DOCUMENT,
    CIBLE_VALEUR,
    GRAVITE_BLOQUANT,
    GRAVITE_IMPORTANT,
    QUI_ENTREPRENEUR,
    SOURCE_CODE,
    FAMILLE_INT,
    FAMILLE_OBS,
    Anomalie,
)
from agents.document_audit_agent.contexte_audit import ContexteAudit
from agents.document_audit_agent.parseur_valeurs import trouver_montants

NOM = "coherence_capital"
LIBELLE = "Cohérence du capital social"
CODE_CONTROLE = "C-03"

# Le nom de la variable diffère entre les deux documents : les statuts
# l'appellent `capital_social`, le pacte `capital` (dans son préambule). Écrire
# l'un des deux aurait donné zéro anomalie sur l'autre document -- silencieusement.
VARIABLES_CAPITAL_PAR_DOCUMENT = {
    "statuts": ("capital_social", "total_capital"),
    "pacte_fondateurs": ("capital",),
}
# `total_capital` est un calcul, pas la donnée : il sert de repli, pas de
# référence, sinon on compare le capital à lui-même.
VARIABLES_REPLI = ("total_capital", "capital")

# Le placeholder du moteur : « (montant du capital social non renseigné) ».
# Reconnaissable, donc traitable comme ce qu'il est.
_RE_PLACEHOLDER = re.compile(r"^\([^)]*non\s+renseign[^)]*\)$", re.IGNORECASE)
_TOLERANCE = Decimal("0.01")


def _sans_accent(texte: str) -> str:
    decompose = unicodedata.normalize("NFD", texte or "")
    return "".join(c for c in decompose if unicodedata.category(c) != "Mn").lower()


def _numerique(brut: str | None) -> tuple[Decimal | None, bool]:
    """(valeur, est_placeholder). `None` si la chaîne n'est pas un nombre."""
    if brut is None:
        return None, False
    texte = " ".join(str(brut).replace("\u00a0", " ").split())
    if not texte:
        return None, False
    if _RE_PLACEHOLDER.match(texte):
        return None, True
    try:
        return Decimal(texte.replace(" ", "")), False
    except (InvalidOperation, ValueError):
        return None, False


def _valeurs_nommees(contexte: ContexteAudit, noms: tuple[str, ...]) -> list[tuple]:
    """(bloc, valeur figee) pour les variables dont le nom est dans `noms`.

    Accepte le suffixe `#N` des variables par associé : `nombre_actions#1` est
    bien `nombre_actions`. Mais deux variables de noms differents ne sont jamais
    confondues, et un nom qui n'est qu'un prefixe d'un autre ne l'est pas non
    plus.
    """
    trouves: list[tuple] = []
    vus: set[tuple[str, str]] = set()
    for bloc in contexte.blocs:
        for figee in bloc.valeurs:
            base = figee.nom_variable.split("#", 1)[0]
            if base not in noms:
                continue
            cle = (bloc.ordre, figee.code_section, figee.nom_variable)
            if cle in vus:
                continue
            vus.add(cle)
            trouves.append((bloc, figee))
    return trouves


def _formatter(valeur: Decimal) -> str:
    arrondi = valeur.normalize()
    if arrondi == arrondi.to_integral_value():
        arrondi = arrondi.to_integral_value()
    return f"{arrondi:,.2f}".replace(",", " ").replace(".", ",")


def executer(contexte: ContexteAudit, precedents: list[Anomalie] | None = None) -> list[Anomalie]:
    precedents = precedents or []
    noms = VARIABLES_CAPITAL_PAR_DOCUMENT.get(contexte.document_type, VARIABLES_REPLI)
    portees = _valeurs_nommees(contexte, noms)
    if not portees:
        return []

    anomalies: list[Anomalie] = []
    valeurs_figees: list[Decimal] = []
    cibles_vides: list[tuple] = []

    # --- le capital, valeur par valeur ----------------------------------
    for bloc, figee in portees:
        valeur, placeholder = _numerique(figee.valeur)

        if placeholder:
            cibles_vides.append((bloc, figee))
            continue
        if valeur is None:
            anomalies.append(
                Anomalie(
                    code="capital_figee_illisible",
                    message_court="Capital enregistré illisible",
                    message=(
                        f"Le capital enregistré pour « {figee.nom_variable} » est "
                        f"« {figee.valeur} », qui n'est pas un nombre. Ce bloc n'a pas "
                        f"été comparé au profil."
                    ),
                    gravite=GRAVITE_IMPORTANT,
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_OBS,
                    cible_type=CIBLE_VALEUR,
                    cible=figee.code_section,
                    cible_libelle=bloc.titre,
                    champ=figee.nom_variable,
                    valeur_actuelle=str(figee.valeur),
                    qui_intervient=QUI_ENTREPRENEUR,
                    source=SOURCE_CODE,
                    confiance=CONFIANCE_HAUTE,
                    incertitude="La valeur enregistrée n'a pas pu être lue comme un nombre.",
                )
            )
            continue

        valeurs_figees.append(valeur)

        # --- 1. le profil a-t-il bouge depuis la generation ? -------------
        if contexte.profil.capital_social is not None:
            ecart = valeur - contexte.profil.capital_social
            if abs(ecart) > _TOLERANCE:
                anomalies.append(
                    Anomalie(
                        code="capital_divergent",
                        message_court="Capital différent du profil",
                        message=(
                            f"Le document a été généré avec un capital de "
                            f"{_formatter(valeur)}, votre profil indique "
                            f"{_formatter(contexte.profil.capital_social)}, soit un écart "
                            f"de {_formatter(abs(ecart))}."
                        ),
                        gravite=GRAVITE_IMPORTANT,
                        code_controle=CODE_CONTROLE,
                        famille=FAMILLE_OBS,
                        cible_type=CIBLE_ARTICLE,
                        cible=bloc.code_section,
                        cible_libelle=bloc.titre,
                        champ=figee.nom_variable,
                        valeur_actuelle=_formatter(valeur),
                        qui_intervient=QUI_ENTREPRENEUR,
                        source=SOURCE_CODE,
                        confiance=CONFIANCE_HAUTE,
                        notes=[
                            "Valeur figée à la génération : c'est le document, et non une "
                            "erreur de lecture, qui diffère du profil.",
                        ],
                    )
                )

    # --- 2. le capital figé est-il dit quelque part dans le document ? ---
    # Question EXISTENTIELLE, et non « tout montant vaut le capital » : un
    # bloc d'apports contient le capital, chaque apport, le surplus et la valeur
    # nominale. Comparer chacun au capital ne produit que du bruit.
    if valeurs_figees:
        imprimes: set[Decimal] = set()
        illisibles: list[str] = []
        for bloc in contexte.blocs:
            for montant in trouver_montants(bloc.texte):
                if montant.valeur is None or montant.ambigu:
                    illisibles.append(montant.brut)
                    continue
                imprimes.add(montant.valeur)
        manquants = [v for v in valeurs_figees if v not in imprimes]
        if manquants and len(imprimes) > 0:
            blocs_premier = portees[0][0]
            anomalies.append(
                Anomalie(
                    code="capital_non_imprime",
                    message_court="Capital enregistré absent du texte",
                    message=(
                        f"Le document a enregistré un capital de "
                        f"{_formatter(manquants[0])}, mais ce montant n'apparaît dans "
                        f"aucun des {len(imprimes)} montants imprimés du document."
                    ),
                    gravite=GRAVITE_IMPORTANT,
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_INT,
                    cible_type=CIBLE_ARTICLE,
                    cible=blocs_premier.code_section,
                    cible_libelle=blocs_premier.titre,
                    qui_intervient=QUI_ENTREPRENEUR,
                    source=SOURCE_CODE,
                    confiance=CONFIANCE_HAUTE,
                    notes=[
                        "Incohérence interne : ce que le générateur a enregistré et ce "
                        "qu'il a imprimé ne disent pas la même chose.",
                    ],
                )
            )
        elif manquants and not imprimes:
            anomalies.append(
                Anomalie(
                    code="capital_verification_impossible",
                    message_court="Aucun montant lisible dans le document",
                    message=(
                        "Aucun montant du document n'a pu être lu, donc le capital "
                        "enregistré n'a pas pu être vérifié dans le texte."
                    ),
                    gravite=GRAVITE_IMPORTANT,
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_INT,
                    cible_type=CIBLE_DOCUMENT,
                    source=SOURCE_CODE,
                    confiance=CONFIANCE_HAUTE,
                    incertitude=(
                        f"{len(illisibles)} montant(s) illisible(s) : "
                        + ", ".join(repr(m) for m in illisibles[:5])
                    ),
                )
            )

    # --- 3. le capital n'a jamais ete saisi ----------------------------
    if cibles_vides:
        for bloc, figee in cibles_vides:
            anomalies.append(
                Anomalie(
                    code="capital_non_renseigne",
                    message_court="Capital jamais renseigné",
                    message=(
                        f"Le document a été généré sans capital renseigné : à la place "
                        f"de la valeur, le texte porte « {figee.valeur} »."
                    ),
                    gravite=GRAVITE_BLOQUANT,
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_INT,
                    cible_type=CIBLE_VALEUR,
                    cible=figee.code_section,
                    cible_libelle=bloc.titre,
                    champ=figee.nom_variable,
                    valeur_actuelle=str(figee.valeur),
                    qui_intervient=QUI_ENTREPRENEUR,
                    source=SOURCE_CODE,
                    confiance=CONFIANCE_HAUTE,
                    notes=[
                        "Un capital absent bloque le dépôt : le document ne peut pas "
                        "être enregistré en l'état.",
                    ],
                )
            )
    return anomalies
