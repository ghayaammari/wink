"""C-03 — Le capital du document, la valeur figée et le profil.

## Les trois chiffres, et ce qu'on compare vraiment

| Source | Ce qu'elle dit | État |
|---|---|---|
| Le PDF imprimé | « 20000.00 euros » | figé à la génération |
| `document_generation_variable_values` | `20000` | figé à la génération |
| `project_legal_profiles.capital_social` | `25000` | **vivant** |

Ce contrôle ne fait plus que la comparaison INTERNE ci-dessous (le capital figé
est-il dit dans le texte ?) et le signalement du capital jamais saisi.

### Ce qui n'est plus ici : valeur figée ≠ profil

La comparaison au profil vivant (`identite_capital_divergente`) est faite par C-04
(`coherence_identite.py`), avec tous les autres champs de `project_legal_profiles`
et le même comparateur (`comparer_nombre`, tolérance d'un centime). Elle était
dupliquée ici, avec sa propre lecture de nombre et sa propre tolérance : deux
implémentations de « comparer un nombre » qui pouvaient diverger en silence.

### Le capital est-il imprimé ?  ->  l'anomalie de cohérence interne

Ce qu'il faut vérifier, c'est que **la valeur figée se retrouve dans le texte
imprimé**, pas que chaque montant imprimé soit égal au capital.

J'avais d'abord écrit l'inverse — « tout montant du bloc doit valoir le
capital » — et le coffre-fort l'a refusé en 22 anomalies sur 2 documents : un
bloc d'apports contient le capital, les apports de chaque associé, le surplus,
la valeur nominale. Comparer chacun à 20 000 ne peut donner que du bruit.

La bonne question est **existentielle** : le document dit-il quelque part le
capital qu'il a enregistré ? Si oui, rien à signaler. Si non, le document ne
s'énonce pas sur son propre capital.

## L'identité arithmétique : actions × valeur nominale = capital

Troisième vérification INTERNE : `nombre_actions × valeur_nominale` doit égaler le
capital, **tous trois lus dans le document** (jamais dans le profil : c'est une
question de cohérence du document avec lui-même).

C'est un **filet de sécurité** : la prévalidation de la génération
(`statuts_sas_prevalidation.py`) bloque déjà cette identité avant de produire des
statuts. Elle ne devrait donc jamais se déclencher sur un document récent ; elle
protège ceux générés avant que la règle existe.

Le contrôle ne conclut que si chacune des trois grandeurs a **une seule valeur
lisible** dans le document. Plusieurs valeurs distinctes (ex. une valeur nominale
différente par associé) ou une valeur illisible : il ne devine pas laquelle
retenir, il s'abstient. `nombre_actions` est lu en correspondance **exacte** (le
total), jamais `nombre_actions#N` (le calcul propre à un associé).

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
    Anomalie,
)
from agents.document_audit_agent.compareurs import comparer_nombre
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
# Arrondi de lecture du PDF : un centime n'est pas un ecart (meme regle que C-04).
_TOLERANCE_MONTANT = Decimal("0.01")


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


def _valeur_unique(contexte: ContexteAudit, noms: tuple[str, ...], *, suffixe: bool):
    """(valeur, bloc, figee) si `noms` n'a qu'UNE valeur numérique distincte dans
    tout le document, sinon `None`.

    Plusieurs valeurs distinctes, ou aucune lisible : on ne choisit pas. Prendre
    la première produirait un signalement qui dépend de l'ordre des blocs.
    """
    valeurs: dict[Decimal, tuple] = {}
    for bloc in contexte.blocs:
        for figee in bloc.valeurs_nommees(noms, suffixe=suffixe):
            valeur, _placeholder = _numerique(figee.valeur)
            if valeur is not None:
                valeurs.setdefault(valeur, (bloc, figee))
    if len(valeurs) != 1:
        return None
    (valeur, (bloc, figee)), = valeurs.items()
    return valeur, bloc, figee


def _identite_actions(contexte: ContexteAudit, capitaux: list[Decimal], portees: list[tuple]):
    """`nombre_actions × valeur_nominale = capital`, ou `None` si rien à dire."""
    if len(set(capitaux)) != 1:
        return None
    capital = capitaux[0]
    actions = _valeur_unique(contexte, ("nombre_actions",), suffixe=False)
    nominal = _valeur_unique(contexte, ("valeur_nominale",), suffixe=True)
    if actions is None or nominal is None:
        return None
    nb, _bloc_a, _figee_a = actions
    vn, _bloc_n, _figee_n = nominal
    produit = nb * vn
    if comparer_nombre(produit, str(capital), tolerance=_TOLERANCE_MONTANT).egal:
        return None
    bloc, figee = next(
        (b, f) for b, f in portees if _numerique(f.valeur)[0] == capital
    )
    return Anomalie(
        code="capital_incoherent_actions",
        message_court="Actions et capital social incohérents",
        message=(
            f"Le document enregistre {_formatter(nb).removesuffix(',00')} actions de {_formatter(vn)} de "
            f"valeur nominale, soit {_formatter(produit)}, mais un capital de "
            f"{_formatter(capital)}."
        ),
        gravite=GRAVITE_BLOQUANT,
        code_controle=CODE_CONTROLE,
        famille=FAMILLE_INT,
        cible_type=CIBLE_VALEUR,
        cible=figee.code_section,
        cible_libelle=bloc.titre,
        champ=figee.nom_variable,
        valeur_actuelle=_formatter(capital),
        qui_intervient=QUI_ENTREPRENEUR,
        source=SOURCE_CODE,
        confiance=CONFIANCE_HAUTE,
        notes=[
            "Filet de sécurité : la génération refuse déjà cette identité. Un document "
            "récent qui la viole signale un défaut d'assemblage, pas une saisie.",
        ],
    )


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
            # Valeur enregistrée illisible (ni nombre, ni placeholder) : non
            # vérifiable ici. C-04 la signale (`identite_non_comparable`) quand
            # le profil a un capital à lui opposer.
            continue

        valeurs_figees.append(valeur)

    # --- le capital figé est-il dit quelque part dans le document ? ---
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

    # --- l'identite arithmetique : actions x valeur nominale = capital ---
    identite = _identite_actions(contexte, valeurs_figees, portees)
    if identite is not None:
        anomalies.append(identite)
    return anomalies
