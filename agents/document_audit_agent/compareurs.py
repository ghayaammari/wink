"""Comparateurs partagés par les contrôles « profil ↔ document ».

## Le problème que ces fonctions résolvent

Les trois sources d'une même donnée ne s'écrivent pas pareil :

| Profil | Document |
|---|---|
| `legal_form = "SAS"` | `type_societe = "par actions simplifiée"` |
| `registered_address = {'ligne1': '12 mhamdia', 'ville': 'Ben arous', ...}` | `siege_social = "12 mhamdia, idk, 10241 Ben arous"` |
| `duree_fonctions = "12 ans"` | `duree_fonctions_premier_president = "12 ans"` |
| `pourcentage_capital = 70.00` | `repartition_fondateurs = "ghaya ammari : 70.00 %\\nAhmed ali : 20.00 %"` |

Comparer par égalité de chaîne donnerait un taux de faux positifs de 100 %.
Et c'est le pire type de faux signalement : l'utilisateur verrait « divergence »
sur des données parfaitement concordantes, et cesserait de lire le rapport.

## Trois réponses, jamais deux

`comparer_texte` ne renvoie jamais « égal ou différent ». Il renvoie **trois**
choses, et le troisième cas est le plus important :

- `EGAL` — les deux écritures disent la même chose ;
- `DIFFERENT` — elles disent deux choses différentes, c'est une anomalie ;
- `NON_COMPARABLE` — on ne peut pas trancher (`SAS` contre
  `par actions simplifiée` : synonymes connus mais aucun libellé en commun).

`NON_COMPARABLE` **n'est pas** une anomalie. C'est une incertitude, et elle va
dans le champ `incertitude` de l'anomalie ou dans le périmètre du rapport. Le
contrôle qui ne sait pas dire n'a pas le droit de dire que c'est faux.

## Le placeholder : jamais rempli, pas illisible

Une valeur figée peut être le texte que le moteur met à la place d'une donnée
jamais saisie : `(siège social non renseigné)`, `(capital social non renseigné)`,
`(durée non renseignée)`. Ce n'est pas une valeur difficile à lire, c'est une
valeur **absente** — et le contrôle doit le dire avec les mots du cas, pas
« illisible » (voir `tools/coherence_capital.py`, même distinction).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

EGAL = "egal"
DIFFERENT = "different"
NON_COMPARABLE = "non_comparable"

# Placeholder du moteur : toute valeur entre parenthèses contenant
# « non renseigné ». Le corpus réel en compte une dizaine de variantes
# (« non renseigné », « non renseignée », « non renseignés »…).
_RE_PLACEHOLDER = re.compile(r"^\([^)]*non\s+renseign[^)]*\)$", re.IGNORECASE)

# Les formes juridiques que le projet peut employer des deux côtés. Volontairement
# court : une liste longue serait une source de faux positifs, et le chantier n'a
# pas de juriste pour la faire relire. Ce qui n'est pas dans la liste n'est pas
# déclaré divergent, il est déclaré non comparable.
#
# Chaque forme est un ENSEMBLE DE MOTS, et une chaîne y est reconnue si tous
# ces mots y figurent. C'est nécessaire parce que le corpus réel contient
# `par actions simplifiée` (sans « societe ») et `SAS` : une correspondance
# par chaîne entière ne les rapprocherait pas, et le contrôle signalerait une
# divergence sur la donnée la plus stable d'un dossier.
FORMES_JURIDIQUES: dict[str, set[frozenset[str]]] = {
    "sas": [
        {"sas"},
        {"actions", "simplifiee"},
    ],
    "sarl": [
        {"sarl"},
        {"responsabilite", "limitee"},
    ],
    "sa": [
        {"sa"},
        {"actions", "anonyme"},
    ],
    "sasu": [
        {"sasu"},
        {"actions", "simplifiee", "unipersonnelle"},
    ],
    "scic": [
        {"scic"},
        {"cooperative", "interet", "collectif"},
    ],
    "sci": [
        {"sci"},
        {"civile", "immobiliere"},
    ],
    "snc": [
        {"snc"},
        {"nom", "collectif"},
    ],
    "eurl": [
        {"eurl"},
        {"unipersonnelle", "responsabilite", "limitee"},
    ],
    "association": [
        {"association"},
        {"1901"},
    ],
}


def sans_accent(texte: str) -> str:
    decompose = unicodedata.normalize("NFD", texte or "")
    return "".join(c for c in decompose if unicodedata.category(c) != "Mn")


def normaliser(texte: str) -> str:
    """Forme de comparaison : minuscules, sans accents, ponctuation en espace,
    espaces contractes. `SAS` / `société par actions simplifiée` /
    « Société  par   actions simplifiée » donnent la même chaîne."""
    nettoye = sans_accent(texte or "").lower()
    nettoye = nettoye.replace("'", " ").replace("\u2019", " ")
    nettoye = re.sub(r"[^a-z0-9]+", " ", nettoye)
    return re.sub(r"\s+", " ", nettoye).strip()


def jetons(texte: str) -> set[str]:
    """L'ensemble des mots significatifs, pour une comparaison insensible à
    l'ordre. Une adresse s'écrit `12 mhamdia, idk, 10241 Ben arous` côté
    document et `{'ville': 'Ben arous', 'ligne1': '12 mhamdia'}` côté profil : les
    deux donnent le même ensemble."""
    return {mot for mot in normaliser(texte).split() if len(mot) > 1}


def contient_nom(connu: str, texte: str) -> bool:
    """Le `texte` Designe-t-il la personne `connu` ?

    **Contenance**, pas égalité. Le cas mesuré : le projet connaît
    l'associée « Logo life » et son représentant « be anli » ; le document écrit
    « Logo life, représentée par Ali be anli ». Une égalité d'ensembles de mots
    dirait « inconnu » et C-05 signalerait six fois un signataire absent du
    projet — un faux signalement sur la seule anomalie qui, elle, importait.

    La contenance est en revanche un vrai risque de confusion : le projet
    connaît « Ahmed ali » et le document écrit « Ali be anli ». La règle
    exige donc qu'AHMED soit présent, pas seulement ALI. Un nom de famille seul
    ne suffit pas, et c'est délibéré.
    """
    mots_connus = jetons(connu)
    if not mots_connus:
        return False
    if mots_connus <= jetons(texte):
        return True
    # Un nom composé peut n'être connu que par son nom de famille, à condition
    # que ce soit un mot long et seul dans le document.
    if len(mots_connus) == 1 and next(iter(mots_connus)) in jetons(texte):
        return len(next(iter(mots_connus))) >= 3
    return False


def est_placeholder(valeur: str | None) -> bool:
    return bool(valeur) and bool(_RE_PLACEHOLDER.match(" ".join(str(valeur).split())))


@dataclass
class Comparaison:
    statut: str
    motif: str | None = None

    @property
    def egal(self) -> bool:
        return self.statut == EGAL

    @property
    def different(self) -> bool:
        return self.statut == DIFFERENT

    @property
    def non_comparable(self) -> bool:
        return self.statut == NON_COMPARABLE


def comparer_texte(profil: str | None, document: str | None) -> Comparaison:
    """Deux chaînes qui disent la même chose, ou pas.

    L'ensemble des mots est compare avant la chaîne entière : un profil qui
    porte une adresse structurée et un document qui la met à plat ne peuvent pas
    être égaux caractère par caractère, mais le sont par leurs mots.
    """
    if profil is None or document is None:
        return Comparaison(NON_COMPARABLE, "l'une des deux sources est absente")
    if est_placeholder(profil) or est_placeholder(document):
        return Comparaison(NON_COMPARABLE, "valeur jamais renseignée")
    a, b = normaliser(profil), normaliser(document)
    if not a or not b:
        return Comparaison(NON_COMPARABLE, "valeur vide après normalisation")
    if a == b:
        return Comparaison(EGAL)
    if jetons(profil) and jetons(profil) == jetons(document):
        return Comparaison(EGAL)
    return Comparaison(DIFFERENT, f"profil « {a} » / document « {b} »")


def _cle_forme(mots: set[str]) -> str | None:
    """La forme juridique designee par un ensemble de mots, ou `None`.

    On renvoie la plus SPECIFIQUE des formes reconnues : `sasu` plutôt que
    `sas`, parce qu'un unipersonnelle n'est pas un « simplement » simplifiée et
    que le confondre ferait manquer une vraie divergence.
    """
    trouvees = [
        cle for cle, formes in FORMES_JURIDIQUES.items() if any(f <= mots for f in formes)
    ]
    if not trouvees:
        return None
    return max(trouvees, key=lambda cle: max(len(f) for f in FORMES_JURIDIQUES[cle]))


def comparer_forme_juridique(profil: str | None, document: str | None) -> Comparaison:
    """Comme `comparer_texte`, mais en passant par une table de synonymes.

    `SAS` et `par actions simplifiée` sont la même forme : sans table, le
    contrôle les déclarerait divergents, ce qui serait un faux signalement
    sur la donnée la plus stable d'un dossier.

    Et le cas inverse, tout aussi important : `SAS` et `SARL` sont **tous
    deux connus**, donc on peut affirmer qu'ils diffèrent. Hors table, on ne
    peut rien affirmer — ni « différent », ni « égal ».
    """
    base = comparer_texte(profil, document)
    if base.egal or base.non_comparable:
        return base
    cle_profil = _cle_forme(jetons(profil))
    cle_document = _cle_forme(jetons(document))
    if cle_profil and cle_document:
        if cle_profil == cle_document:
            return Comparaison(EGAL)
        return Comparaison(
            DIFFERENT,
            f"forme « {normaliser(profil)} » ({cle_profil}) contre "
            f"« {normaliser(document)} » ({cle_document})",
        )
    if cle_profil and not cle_document:
        return Comparaison(
            NON_COMPARABLE,
            f"« {normaliser(document)} » n'est pas dans la table des formes",
        )
    if cle_document and not cle_profil:
        return Comparaison(
            NON_COMPARABLE,
            f"« {normaliser(profil)} » n'est pas dans la table des formes",
        )
    return Comparaison(NON_COMPARABLE, "aucune des deux formes n'est dans la table")


def comparer_adresse(profil, document: str | None) -> Comparaison:
    """Le profil stocke l'adresse en JSONB, le document l'imprime à plat.

    Les deux sont ramenés à un ensemble de mots, ce qui rend la comparaison
    insensible à l'ordre et à la ponctuation — et c'est nécessaire, l'ordre
    n'étant pas le même des deux côtés.
    """
    return comparer_texte(adresse_en_texte(profil), document)


def adresse_en_texte(adresse) -> str | None:
    """L'adresse du profil (JSONB, donc un dict) à plat, telle qu'on l'affiche.
    Une chaîne, ou `None`, passe inchangée."""
    if isinstance(adresse, dict):
        return ", ".join(str(v) for v in adresse.values() if v)
    return adresse


def comparer_chiffres(profil, document: str | None) -> Comparaison:
    """Un numéro, comparé sur ses seuls chiffres.

    Le SIREN s'imprime `123 456 789` ou `123456789` selon le rendu, et le projet
    peut le porter dans l'une ou l'autre forme. Une comparaison de chaînes
    dirait « différent » — un faux signalement sur une donnée d'identite.
    """
    chiffres_profil = "".join(c for c in str(profil or "") if c.isdigit())
    chiffres_document = "".join(c for c in str(document or "") if c.isdigit())
    if not chiffres_profil or not chiffres_document:
        return Comparaison(NON_COMPARABLE, "l'une des deux sources n'a pas de chiffre")
    if chiffres_profil == chiffres_document:
        return Comparaison(EGAL)
    return Comparaison(DIFFERENT, f"{chiffres_profil} contre {chiffres_document}")


def comparer_nombre(
    profil, document: str | None, *, tolerance: Decimal = Decimal("0")
) -> Comparaison:
    """Deux nombres écrits différemment. La typographie n'est pas une
    divergence : `20000.00` et `20 000` sont le même nombre.

    `tolerance` : écart absolu toléré, **strict par défaut** (`0`). Un écart
    `<= tolerance` est égal. À réserver aux montants lus dans le texte du PDF,
    où l'arrondi de lecture produit un écart d'un centime qui n'est pas un
    changement (`Decimal("0.01")`). Un entier (nombre d'actions, durée) ne doit
    jamais en recevoir : pour lui, un écart de 1 est un vrai écart.
    """
    if tolerance < 0:
        raise ValueError(f"tolerance négative : {tolerance}")
    if profil is None or document is None:
        return Comparaison(NON_COMPARABLE, "l'une des deux sources est absente")
    if est_placeholder(document):
        return Comparaison(NON_COMPARABLE, "valeur jamais renseignée")
    a = _nombre(profil)
    b = _nombre(document)
    if a is None or b is None:
        return Comparaison(NON_COMPARABLE, f"« {document} » n'est pas un nombre")
    if abs(a - b) <= tolerance:
        return Comparaison(EGAL)
    return Comparaison(DIFFERENT, f"{a} contre {b}")


def _nombre(valeur) -> Decimal | None:
    """Un nombre brut, ou `None`.

    Volontairement SANS `normaliser()` : cette fonction remplace la
    ponctuation par des espaces, donc `70.00` deviendrait `7000` et
    `12,5 euros` deviendrait `12 5 euros`. Un parseur de nombre qui passe par
    la normalisation textuelle est un parseur faux — et c'est ce qui a été
    écrit d'abord, puis attrapé par les tests.
    """
    if isinstance(valeur, Decimal):
        return valeur
    if valeur is None:
        return None
    # Espaces de toute sorte (insécable, fine, normale) : le coffre-fort
    # contient `20 000` et `20 000`.
    texte = re.sub(r"[\s\u00a0\u202f]", "", str(valeur))
    if not re.fullmatch(r"[+-]?[0-9]+([.,][0-9]{1,4})?", texte):
        return None
    try:
        return Decimal(texte.replace(",", "."))
    except InvalidOperation:
        return None


# ---------------------------------------------------------- durees et repartitions

_RE_DUREE = re.compile(r"([0-9]+(?:[.,][0-9]+)?)\s*(ans?|mois|jours?)?", re.IGNORECASE)

# Unités ramenées au singulier, explicitement. `rstrip("s")` donnerait
# « moi » pour « mois » — et une durée en « moi » n'est pas une durée.
_UNITES = {
    "an": "annee",
    "ans": "annee",
    "annee": "annee",
    "annees": "annee",
    "mois": "mois",
    "jour": "jour",
    "jours": "jour",
}


def extraire_duree(texte: str | None) -> tuple[Decimal, str] | None:
    """« 12 ans », « 2ans », « 3 mois » -> (12, 'annee').

    `None` si la valeur n'est pas une durée : « indéterminée » n'est pas une
    durée, et c'est une **absence volontaire** — pas un oubli, pas une erreur.
    """
    if not texte or est_placeholder(texte):
        return None
    correspondance = _RE_DUREE.search(
        re.sub(r"[\s\u00a0\u202f]", "", sans_accent(texte).lower())
    )
    if not correspondance:
        return None
    try:
        nombre = Decimal(correspondance.group(1).replace(",", "."))
    except InvalidOperation:
        return None
    unite = (correspondance.group(2) or "ans").lower()
    return nombre, _UNITES.get(unite, unite)


# « ghaya ammari : 70.00 %\\nAhmed ali : 20.00 % » -> [(nom, Decimal), ...]
#
# Le nom est non-greviste (`.+?`) et la ligne est ancrée de bout en bout, donc
# l'ancre `$` force le retour arriere jusqu'au BON deux-points : un nom qui
# contient lui-meme un deux-points — « Logo life : SAS : 100.00 % » — est lu
# correctement. Un `[^:\n]+` l'aurait refuse silencieusement, donc cet
# associé aurait disparu du controle sans aucun signal.
_RE_REPARTITION = re.compile(
    r"^\s*(?P<nom>.+?)\s*:\s*(?P<pourcentage>[0-9]+(?:[.,][0-9]{1,2})?)\s*%?\s*$",
    re.MULTILINE,
)


@dataclass
class QuotePart:
    nom: str
    pourcentage: Decimal | None
    brut: str


def extraire_repartition(texte: str | None) -> list[QuotePart]:
    """Découpe la répartition du capital en parts.

    Le texte figé est une chaîne multi-lignes, une ligne par associé :
    `repartition_fondateurs = "ghaya ammari : 70.00 %\\nAhmed ali : 20.00 %"`.
    C'est la seule façon de retrouver « qui a quel pourcentage » sans relire la
    session -- et sans deviner.
    """
    if not texte or est_placeholder(texte):
        return []
    parts: list[QuotePart] = []
    for correspondance in _RE_REPARTITION.finditer(texte.replace("\r", "")):
        pourcentage = _nombre(correspondance.group("pourcentage"))
        parts.append(
            QuotePart(
                nom=" ".join(correspondance.group("nom").split()),
                pourcentage=pourcentage,
                brut=correspondance.group(0).strip(),
            )
        )
    return parts
