"""Lecture de l'identification des parties dans le TEXTE imprimé du document.

## Pourquoi ce module existe

L'en-tête (« Les soussignés » / « Entre les soussignés ») est une section
`donnee_projet_dynamique` : elle est rendue à la volée par le générateur et ses
valeurs ne sont **pas** persistées dans `document_generation_variable_values`.
La seule trace de ce qui a été imprimé pour un associé est donc le texte du PDF.

## Un parseur ancré sur les gabarits du générateur

Les quatre patrons (statuts / pacte × personne physique / morale) sont émis par
`_render_patron_associe_statuts` et `_render_patron_associe_v2`. On lit ces
phrases-là, avec leurs mots-ancres (« demeurant à », « né(e) le », « au capital
de », « sous le n° »…), pas du texte libre. Si le générateur change un
gabarit, ce module doit changer avec lui — c'est le prix de ne pas persister
l'en-tête, et les tests le rendent visible.

## Ce que le parseur ne fait pas

Il ne devine rien : un en-tête introuvable ou une partie qui ne colle à aucun
patron donne une liste vide / est ignorée. Limite connue : un lieu de naissance
contenant une virgule (« Tunis, Tunisie ») déborde sur la situation matrimoniale
des statuts, car les deux champs sont séparés par « , ».
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_ZONES = {
    "statuts": (
        re.compile(r"Les soussignés\s*,?", re.IGNORECASE),
        re.compile(r"Ont établi", re.IGNORECASE),
    ),
    "pacte_fondateurs": (
        re.compile(r"Entre les soussignés\s*,?", re.IGNORECASE),
        re.compile(r"étant ci-après dénommés", re.IGNORECASE),
    ),
}

# Phrases de liaison du pacte, à retirer avant de découper les parties.
_LIAISONS_PACTE = re.compile(
    r"ci-après dénommés?\s+les\s+«[^»]*»\s*,?|d'une part\s*,?|d'autre part\s*,?",
    re.IGNORECASE,
)
_RE_NUMERO = re.compile(r"(?=\b\d+°\s)")

_DATE = r"(?P<date_naissance>\d{2}/\d{2}/\d{4}|\([^)]*\))"

_RE_PM = re.compile(
    r"^(?:\d+°\s*)?(?P<nom>.+?), (?P<type_societe>.+?) au capital de (?P<capital_social>.+?) (?:euros|€),? "
    r"ayant son siège social à (?P<siege_social>.+?), immatriculée au Registre du commerce et des "
    r"sociétés de (?P<lieu_immatriculation>.+?) sous le (?:n°|numéro) (?P<numero_siren>.+?),? "
    r"représentée par (?P<representant>.+?), (?:es qualités de|en sa qualité de) (?P<representant_qualite>.+?)"
    r"(?:, dûment habilité aux fins des présentes)?$",
    re.IGNORECASE,
)
_RE_PP_STATUTS = re.compile(
    rf"^(?:\d+°\s*)?(?P<nom>.+?), demeurant à (?P<adresse>.+?), né\(e\) le {_DATE} à "
    r"(?P<lieu_naissance>.+?), (?P<situation_et_regime_matrimonial>.+)$",
    re.IGNORECASE,
)
_RE_PP_PACTE = re.compile(
    rf"^(?P<nom>.+?), né\(e\) le {_DATE}, demeurant à (?P<adresse>.+)$",
    re.IGNORECASE,
)


@dataclass
class PartieParsee:
    type_personne: str  # "personne_physique" | "personne_morale"
    nom: str
    champs: dict[str, str] = field(default_factory=dict)
    brut: str = ""


def _normaliser(texte: str) -> str:
    return " ".join(texte.replace(" ", " ").replace(" ", " ").split())


def _zone(texte: str, document_type: str) -> str | None:
    bornes = _ZONES.get(document_type)
    if bornes is None:
        return None
    debut, fin = bornes
    m_debut = debut.search(texte)
    if not m_debut:
        return None
    m_fin = fin.search(texte, m_debut.end())
    if not m_fin:
        return None
    return texte[m_debut.end():m_fin.start()].strip()


# Anciens documents : le séparateur « Et/Ou » du modèle a été imprimé entre le
# groupe des personnes physiques et celui des personnes morales (corrigé depuis
# dans le générateur). On le retire plutôt que de le laisser coller au champ
# précédent (constaté sur le coffre-fort : situation matrimoniale « … Et/Ou »).
_RE_ET_OU_FINAL = re.compile(r"\s*\bEt/Ou\s*$", re.IGNORECASE)


def _decouper(zone: str, document_type: str) -> list[str]:
    if document_type == "statuts":
        morceaux = [_RE_ET_OU_FINAL.sub("", m) for m in _RE_NUMERO.split(zone)]
    else:
        morceaux = re.split(r"\s+et/ou\s+", _LIAISONS_PACTE.sub(" ", zone))
    return [m.strip(" ,") for m in morceaux if m.strip(" ,")]


def _lire_morceau(morceau: str, document_type: str):
    """(type_personne, match) — `(None, None)` si aucun patron ne colle."""
    m = _RE_PM.match(morceau)
    if m:
        return "personne_morale", m
    m = (_RE_PP_STATUTS if document_type == "statuts" else _RE_PP_PACTE).match(morceau)
    return ("personne_physique", m) if m else (None, None)


def morceaux_non_lus(texte: str | None, document_type: str) -> list[str]:
    """Les morceaux de l'en-tête qu'aucun patron ne sait lire.

    Sert au diagnostic sur vrais PDF : c'est le signal qu'un gabarit du
    générateur a changé (ou qu'un champ contient un motif inattendu).
    """
    if not texte:
        return []
    zone = _zone(_normaliser(texte), document_type)
    if not zone:
        return []
    return [m for m in _decouper(zone, document_type) if _lire_morceau(m, document_type)[1] is None]


def lire_parties(texte: str | None, document_type: str) -> list[PartieParsee]:
    """Les associés imprimés dans l'en-tête, ou `[]` si l'en-tête est introuvable."""
    if not texte:
        return []
    zone = _zone(_normaliser(texte), document_type)
    if not zone:
        return []
    parties: list[PartieParsee] = []
    for morceau in _decouper(zone, document_type):
        type_personne, m = _lire_morceau(morceau, document_type)
        if m is None:
            continue  # ne colle à aucun patron : on ne devine pas
        champs = {k: v.strip() for k, v in m.groupdict().items() if k != "nom" and v}
        parties.append(
            PartieParsee(type_personne=type_personne, nom=m.group("nom").strip(), champs=champs, brut=morceau)
        )
    return parties
