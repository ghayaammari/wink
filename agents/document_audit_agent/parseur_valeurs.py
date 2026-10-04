"""Lecture des valeurs imprimées dans un document.

## Pourquoi un parseur et pas une comparaison directe

Un contrôle doit répondre à « le capital du document dit-il la même chose que
le capital du profil ? ». Cela suppose de lire la valeur **telle qu'elle est
imprimée**, et elle ne l'est pas de façon homogène. Mesuré sur les 16
documents réels du coffre-fort :

| Forme imprimée | Exemple | Occurrences |
|---|---|---|
| Point décimal + « euros » en toutes lettres | `20000.00 euros` | 16 |
| Point décimal + 4 décimales | `20000.0000 euros` | 6 |
| Espace comme séparateur de milliers + « euros » | `20 000 euros` | 8 |
| Signe euro | `123.00 €` | 10 |
| Pourcentage | `70.00 %` | 66 |
| Date ISO | `2026-09-30` | 8 |
| Date française | `24/09/2026` | 13 |
| Date en toutes lettres | `1er janvier`, `31 décembre` | 4 |

Le même montant s'écrit donc de six façons, et le même document **mélange les
deux conventions** : les statuts écrivent « euros », le pacte écrit « € ».

## Le piège : les numéros d'article sont des « décimaux »

La forme la plus **fréquente** du corpus n'est pas un montant, c'est `10.7`
(74 occurrences), `10.4` (66), `2.1` (12), `9.5`, `3.1`… Ce sont des numéros
d'article ou de clause. Un parseur naïf les lirait comme 10,7 ou 2,1 et
comparerait un numéro d'article au capital social.

Discriminant mesuré, et il est net : un vrai montant porte **une unité**
(« euros », « € ») **ou** un **groupe de milliers de trois chiffres** séparé
par une espace (`20 000`). Un numéro d'article n'a ni l'un ni l'autre.

```
20 000 euros   -> candidat   (unité + groupe)
123.00 €      -> candidat   (unité)
70.00 %       -> candidat   (unité)
20 000        -> candidat   (groupe de 3, pas d'unité)
10.7          -> REJETE      (ni unité ni groupe)
3.1           -> REJETE
1             -> REJETE
```

D'où la règle : **une valeur n'est retenue que si elle est typable.** Aucun
silence, pas de valeur devinée — une valeur inventée est pire qu'une valeur
absente, parce qu'elle produit une anomalie fausse.

## Le parseur renvoie aussi la position

Un contrôle a besoin de dire *où* il a trouvé la valeur, pour la rattacher au
bloc et donc à l'écran de rédaction. D'où `debut`/`fin` : un parseur qui ne
renverrait qu'un `Decimal` obligerait le contrôle à rechercher.

## Les trois écritures de date ne sont pas interchangeables

Un contrat comporte des dates ISO (saisie d'une date d'assemblée) et des dates
en toutes lettres (« L'exercice social commence le 1er janvier ») qui n'ont
**pas d'année** : leur convertir en 1er janvier d'une année quelconque
inventerait une précision que le document n'a pas. Elles sont donc refusées,
et l'appelant décide ce qu'il en fait.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

TYPE_MONTANT = "montant"
TYPE_POURCENTAGE = "pourcentage"
TYPE_DATE = "date"
TYPE_NOMBRE = "nombre"
TYPE_DATE_PARTIELLE = "date_partielle"   # « 1er janvier » : pas d'annee, refusee

# --- unites -------------------------------------------------------------
# Les deux documents n'emploient pas la meme convention : les statuts ecrivent
# « euros » en toutes lettres (0 signe € dans tout le corpus), le pacte ecrit
# « € ». Il faut donc reconnaitre les deux, et ne jamais supposer l'une.
#
# `(?![a-z...])` et non une frontiere de mot : apres « % » comme apres « € »
# le caractere suivant est une espace, donc une frontiere de mot n'existe pas
# et le motif ne matcherait jamais `90 % du capital`.
# Le groupe ENTIER est optionnel, entre parentheses non capturantes : un `?`
# pose apres une verification negative ne rendrait que la verification
# optionnelle, et l'unite resterait obligatoire -- donc `20 000` sans unite
# ne serait jamais trouve.
_UNITE_MONTANT = r"(?:\s*(?:€|euros?)(?![a-zÀ-ÿ]))?"
# L'unite reste OBLIGATOIRE pour un pourcentage : sans elle, `10.7`
# deviendrait 10,7 %, c'est-a-dire un numero d'article lu comme un taux.
_UNITE_POURCENTAGE = r"\s*(?:%|pour\s+cent|pourcent)(?![a-zÀ-ÿ])"

# Separateur de milliers : espace, espace insecable, espace fine, tiret fin.
# Jamais un point ni une virgule : en francais ce sont des separateurs
# decimaux, et les deux se ressemblent.
_MILLIERS = r"[    '-]"

# Groupe de milliers : uniquement des groupes de 3 chiffres apres le premier.
# `20 000` oui, `1 000` oui, `10 1` non, `10 7` non. C'est ce qui distingue un
# montant de `10.7`.
_GROUPE = rf"[0-9]+(?:{_MILLIERS}[0-9]{{3}})+"

_MONTANT = re.compile(
    rf"(?<![\d,.])(?:{_GROUPE}|[0-9]+)(?:[.,][0-9]{{1,4}})?{_UNITE_MONTANT}"
)
_POURCENTAGE = re.compile(
    rf"(?<![\d,.])(?:{_GROUPE}|[0-9]+)(?:[.,][0-9]{{1,4}})?{_UNITE_POURCENTAGE}"
)

_DATE_ISO = re.compile(r"(?<![\d])([0-9]{4})-([0-9]{2})-([0-9]{2})(?![\d])")
_DATE_FR = re.compile(r"(?<![\d])([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})(?![\d])")
_MOIS = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11,
    "decembre": 12,
}
_DATE_TEXTE = re.compile(
    r"(?<![\d])([0-9]{1,2})(?:er|ème)?\s+"
    r"(janvier|f[eé]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[eé]cembre)"
    r"(?:\s+([0-9]{4}))?(?![\d])",
    re.IGNORECASE,
)

# Unites a retirer avant de chercher le separateur decimal. Indispensable :
# `20000.0000 euros` ne se termine pas par un chiffre, donc une recherche
# ancree en fin de chaine ne voit pas le point et concatene en 200000000.
_UNITE_TRAINE = re.compile(
    r"\s*(?:%|€|euros?|pour\s+cent|pourcent)\s*$", re.IGNORECASE
)
_UNITE_PRESENTE = re.compile(r"(?:%|€|euros?|pour\s+cent|pourcent)", re.IGNORECASE)


@dataclass
class ValeurLue:
    """Une valeur lue dans le texte, avec sa position et son type."""

    valeur: Decimal | date | None
    type_valeur: str
    brut: str
    debut: int
    fin: int
    ambigu: bool = False
    motif: str | None = None
    """Pourquoi la valeur est ambigue, ou absente. Jamais `None` si
    `valeur is None` : une absence doit toujours etre explicable."""

    @property
    def montant(self) -> Decimal | None:
        return self.valeur if isinstance(self.valeur, Decimal) else None

    def to_dict(self) -> dict:
        return {
            "valeur": str(self.valeur) if self.valeur is not None else None,
            "type_valeur": self.type_valeur,
            "brut": self.brut,
            "debut": self.debut,
            "fin": self.fin,
            "ambigu": self.ambigu,
            "motif": self.motif,
        }


# --------------------------------------------------------------- normalisation

def _sans_accents(texte: str) -> str:
    decompose = unicodedata.normalize("NFD", texte or "")
    return "".join(c for c in decompose if unicodedata.category(c) != "Mn").lower()


def normaliser_nombre(brut: str) -> tuple[Decimal | None, bool, str | None]:
    """Chaine numerique -> `Decimal`. Renvoie `(valeur, ambigu, motif)`.

    Accepte une unite en suffixe : `20000.00 euros` et `20 000` sont lus comme
    on les écrit.

    `ambigu` est vrai quand la lecture n'est pas certaine : `1.234` peut etre
    1,234 ou 1234. Le contrat est de **signaler** l'ambiguite, pas de choisir
    en silence -- un montant faux produit une anomalie fausse.
    """
    if not brut or not brut.strip():
        return None, False, "chaine vide"
    mot = _UNITE_TRAINE.sub("", _sans_accents(brut)).strip()
    if not mot:
        return None, False, "chaine vide"

    ambigu = False
    motif = None

    # Le separateur decimal est le DERNIER point ou virgule suivi de 1 a 4
    # chiffres. En francais la virgule est le separateur decimal, mais le
    # corpus reel imprime des points (`20000.00`) : les deux sont acceptes.
    correspondance = re.search(r"[.,]([0-9]{1,4})$", mot)
    if correspondance:
        avant = mot[: correspondance.start()]
        apres = correspondance.group(1)
        # Un point suivi d'EXACTEMENT trois chiffres est le seul cas
        # vraiment ambigu : `1.234` peut etre 1,234 ou 1234, et la presence
        # d'une unite ne tranche rien (`1.234 euros` reste ambigu). Les
        # autres formes du corpus ne le sont pas : `20000.00` a deux
        # decimales, `14000.0000` en a quatre, et un groupe de milliers
        # tranche aussi (`20 000.00`).
        if correspondance.group(0).startswith(".") and len(apres) == 3 and not re.search(
            rf"[0-9]{_MILLIERS}[0-9]{{3}}", avant
        ):
            ambigu = True
            motif = (
                f"{brut!r} : le point peut etre un separateur decimal "
                f"({apres}) ou un separateur de milliers."
            )
        chiffres = re.sub(r"[^0-9]", "", avant)
        if not chiffres:
            return Decimal(f"0.{apres}"), ambigu, motif
    else:
        chiffres = re.sub(r"[^0-9]", "", mot)

    if not chiffres:
        return None, True, f"{brut!r} : aucun chiffre exploitable"
    try:
        if correspondance:
            return Decimal(int(chiffres)) + Decimal(f"0.{apres}"), ambigu, motif
        return Decimal(int(chiffres)), ambigu, motif
    except (InvalidOperation, ValueError) as exc:  # pragma: no cover
        return None, True, f"{brut!r} : conversion impossible ({exc})"


def _a_un_separateur_de_mille(brut: str) -> bool:
    """Vrai si la chaine porte un groupe de milliers (`20 000`, `123 123`).

    C'est le discriminant qui ecarte les numeros d'article : `20 000` est un
    candidat, `10.7` n'en est pas un.
    """
    return re.search(rf"[0-9]{_MILLIERS}[0-9]{{3}}(?![0-9])", brut) is not None


def _a_une_unite(brut: str, motif_unite: str) -> bool:
    return re.search(rf"{motif_unite}$", brut, re.IGNORECASE) is not None


# ------------------------------------------------------------------ scanners

def trouver_montants(texte: str) -> list[ValeurLue]:
    """Tous les montants de `texte`, avec leur position.

    Retient une suite de chiffres SI elle porte une unite monetaire (€, euros)
    **OU** si elle porte un groupe de milliers. Le reste -- numeros d'article,
    numeros de clause, nombres d'une liste -- est ecarte.
    """
    trouves: list[ValeurLue] = []
    for correspondance in _MONTANT.finditer(texte or ""):
        brut = correspondance.group(0).strip()
        if not brut:
            continue
        if not _a_une_unite(brut, r"\s*(?:€|euros?)(?![a-zÀ-ÿ])") and not _a_un_separateur_de_mille(brut):
            continue
        valeur, ambigu, motif = normaliser_nombre(brut)
        trouves.append(
            ValeurLue(valeur, TYPE_MONTANT, brut,
                      correspondance.start(), correspondance.end(), ambigu, motif)
        )
    return trouves


def trouver_pourcentages(texte: str) -> list[ValeurLue]:
    """Tous les pourcentages. L'unite est obligatoire : sans elle, `10.7`
    deviendrait 10,7 % -- c'est-a-dire un numero d'article."""
    trouves: list[ValeurLue] = []
    for correspondance in _POURCENTAGE.finditer(texte or ""):
        brut = correspondance.group(0).strip()
        if not brut:
            continue
        valeur, ambigu, motif = normaliser_nombre(brut)
        trouves.append(
            ValeurLue(valeur, TYPE_POURCENTAGE, brut,
                      correspondance.start(), correspondance.end(), ambigu, motif)
        )
    return trouves


def trouver_dates(texte: str) -> list[ValeurLue]:
    """Toutes les dates, en trois ecritures : ISO, francaise, et en toutes
    lettres. Les deux premieres sont datees et utilisables ; la troisieme est
    renvoyee avec `valeur=None` et `type_valeur='date_partielle'`."""
    texte = texte or ""
    trouves: list[ValeurLue] = []
    # ISO : les groupes sont (annee, mois, jour)
    for correspondance in _DATE_ISO.finditer(texte):
        annee, mois, jour = (int(g) for g in correspondance.groups())
        trouves.append(
            _vers_date(annee, mois, jour, correspondance, TYPE_DATE)
        )
    # Francaise : les groupes sont (jour, mois, annee) -- ATTENTION, ordre
    # inverse de l'ISO. Confondre les deux donnait `date(24, 9, 2026)`, donc
    # une date invalide signalee a tort sur chaque date francaise du corpus.
    for correspondance in _DATE_FR.finditer(texte):
        jour, mois, annee = (int(g) for g in correspondance.groups())
        trouves.append(
            _vers_date(annee, mois, jour, correspondance, TYPE_DATE)
        )
    for correspondance in _DATE_TEXTE.finditer(texte):
        jour = int(correspondance.group(1))
        mois = _MOIS.get(_sans_accents(correspondance.group(2)).strip())
        annee = correspondance.group(3)
        debut, fin = correspondance.start(), correspondance.end()
        brut = correspondance.group(0)
        if annee is None:
            trouves.append(
                ValeurLue(None, TYPE_DATE_PARTIELLE, brut, debut, fin, True,
                          "date en toutes lettres sans année : "
                          "aucune année ne peut être inventée")
            )
            continue
        trouves.append(_vers_date(int(annee), mois, jour, correspondance, TYPE_DATE))
    trouves.sort(key=lambda v: v.debut)
    return trouves


def _vers_date(annee: int, mois: int | None, jour: int, correspondance, type_valeur: str) -> ValeurLue:
    brut = correspondance.group(0)
    if mois is None:
        return ValeurLue(None, type_valeur, brut, correspondance.start(),
                         correspondance.end(), True, "mois inconnu")
    try:
        return ValeurLue(date(annee, mois, jour), type_valeur, brut,
                         correspondance.start(), correspondance.end())
    except ValueError as exc:
        return ValeurLue(None, type_valeur, brut, correspondance.start(),
                         correspondance.end(), True, f"date inexistante : {exc}")


# ------------------------------------------------------------ lectures unitaires

def analyser_montant(texte: str) -> ValeurLue | None:
    """Le premier montant de `texte`, ou `None`. Prévu pour une valeur isolee
    (« 20000.00 euros ») : si le texte en contient plusieurs, l'appelant doit
    utiliser `trouver_montants`."""
    trouves = trouver_montants(texte)
    return trouves[0] if trouves else None


def analyser_date(texte: str) -> date | None:
    """La premiere date **datee** de `texte`. Une date en toutes lettres sans
    annee renvoie `None` : l'annee n'est pas inventable."""
    for valeur in trouver_dates(texte):
        if valeur.type_valeur == TYPE_DATE and not valeur.ambigu and valeur.valeur is not None:
            return valeur.valeur
    return None


def trouver_nombres(texte: str) -> list[ValeurLue]:
    """Tous les nombres, unite ou pas. Pour les controles qui comptent (combien
    d'associes cites, combien de clauses) et qui n'ont rien a voir avec la
    typographie financiere. Un article reste compte ici -- c'est voulu."""
    trouves: list[ValeurLue] = []
    for correspondance in re.finditer(r"(?<![\w.,])[0-9]+(?:[.,][0-9]{1,4})?", texte or ""):
        brut = correspondance.group(0)
        valeur, ambigu, motif = normaliser_nombre(brut)
        trouves.append(
            ValeurLue(valeur, TYPE_NOMBRE, brut,
                      correspondance.start(), correspondance.end(), ambigu, motif)
        )
    return trouves
