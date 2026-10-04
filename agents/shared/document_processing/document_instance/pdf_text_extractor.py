"""Extraction de la couche texte d'un PDF de document genere par Wink.

**Zero appel LLM.** Le PDF produit par `pdf_rendering_service.render_document_as_pdf`
est du texte reel (reportlab `Paragraph`), pas une image : `pypdf` extrait
exactement, sans OCR. Verifie sur les PDF reels de l'utilisateur
(docs/analyse-explication-document/constat-pdf-reel.md).

Deux difficultes mesurees, qui dictent tout le design de ce module :

**1. Une ancre n'est PAS retrouvable par egalite de chaine.** Sur les statuts,
le libelle est produit par `libelle_article()` -> tiret demi-cadratin. Sur le
pacte, le gabarit stocke un tiret simple. Les deux cohabitent dans le meme PDF.
S'y ajoutent les apostrophes typographiques, les espaces insecables, et les
accents qui peuvent etre composes ou decomposes. D'ou `canoniser()`.

**2. On cherche dans le texte canonique mais on rend le texte ORIGINAL** --
accents, `€`, apostrophes, tirets -- parce que ce sont ces caracteres que
l'agent d'explication doit expliquer et que les controles doivent comparer.
D'ou la table d'index : pour chaque caractere canonique, sa position dans le
texte original. Sans elle, la decoupe ne pourrait pas rendre le texte.

Les ancres viennent des **signets PDF** (outline), pas du gabarit : le gabarit
liste 29 ancres pour les statuts alors que le document n'en imprime que 16
(les articles non coches par l'utilisateur sont absents, et la numerotation
est recalculee au rendu). Le signet, lui, donne la liste reelle, deja numerotee,
dans l'ordre du document, avec la page.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from io import BytesIO

from pypdf import PdfReader

# Ponctuation unicisee avant recherche. Volontairement etroit : la
# normalisation doit supprimer les differences REELLES entre le gabarit et le
# PDF, pas rendre la recherche permissive au point de trouver n'importe quoi.
_APOSTROPHES = "\u2019\u2018\u201b\u2032"
_TIRETS = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\u00ad"
_ESPACES = "\u00a0\u202f\u2007\u2009\u200a"
_CARACTERES_GARDES = frozenset("abcdefghijklmnopqrstuvwxyz0123456789'- ")
_ALPHANUMERIQUES = frozenset("abcdefghijklmnopqrstuvwxyz0123456789")


class ExtractionPdfError(Exception):
    """Le PDF ne peut pas etre lu (corrompu, protege, pas un PDF)."""


@dataclass
class AncresPdf:
    """Une entree de signet PDF : un bloc titre, dans l'ordre du document."""

    libelle: str
    page: int          # 0-based
    ordre: int


@dataclass
class ExtractionPdf:
    texte: str
    texte_canonique: str
    # `index_canonique[i]` = position de `texte_canonique[i]` dans `texte`.
    index_canonique: list[int] = field(default_factory=list)
    pages: list[str] = field(default_factory=list)
    ancres: list[AncresPdf] = field(default_factory=list)

    def position_reelle(self, debut_canonique: int, fin_canonique: int) -> tuple[int, int]:
        """Traduit une plage canonique en plage reelle (debut inclus, fin exclue).

        La borne de FIN est la position reelle du **prochain caractere
        canonique**, et non celle du precedent + 1 : la normalisation SUPPRIME
        des caracteres du texte original (diacritiques, espaces en double,
        ponctuation devenue espace puis fusionnee), donc le caractere canonique
        precedent peut se trouver bien avant la coupure reelle. Prendre
        `precedent + 1` amputait le bloc de tout ce qui se trouvait entre les
        deux -- mesure sur un PDF de statuts : le preambule perdait « »). »).

        Cas particulier de la fin de document : on rend `texte` en entier, sinon
        le dernier bloc perd sa ponctuation finale.
        """
        debut = self.index_canonique[debut_canonique]
        if fin_canonique >= len(self.texte_canonique):
            return debut, len(self.texte)
        return debut, self.index_canonique[fin_canonique]

    def page_de(self, position: int) -> int:
        """Page (0-based) contenant la position donnee dans le texte concatene."""
        curseur = 0
        for numero, contenu in enumerate(self.pages):
            suivant = curseur + len(contenu) + 1  # le collage ajoute "\n"
            if position < suivant:
                return numero
            curseur = suivant
        return max(0, len(self.pages) - 1)


def _canoniser_caractere(caractere: str) -> str:
    """Un caractere -> sa forme de recherche (0 a 1 caractere)."""
    if caractere in _APOSTROPHES:
        return "'"
    if caractere in _TIRETS:
        return "-"
    if caractere in _ESPACES or caractere.isspace():
        return " "
    caractere = caractere.lower()
    if caractere not in _CARACTERES_GARDES:
        return " "
    return caractere


def _canoniser(texte: str) -> tuple[str, list[int]]:
    """Texte canonique + position reelle de chaque caractere canonique.

    Les diacritiques sont retires (NFD puis abandon des `Mn`) : « é » et « e »
    deviennent le meme caractere canonique, indexe sur la position du « é »
    d'origine. Les espaces consecutifs sont fuses en un seul -- indispensable,
    car le gabarit et le rendu n'ont pas toujours le meme nombre d'espaces --
    et l'index reste aligne puisqu'un caractere fusionne n'est pas indexe.
    """
    canon: list[str] = []
    index: list[int] = []
    for position, caractere in enumerate(texte):
        for decompose in unicodedata.normalize("NFD", caractere):
            if unicodedata.category(decompose) == "Mn":
                continue
            forme = _canoniser_caractere(decompose)
            if forme == " " and (not canon or canon[-1] == " "):
                continue  # pas d'espace double, pas d'espace de tete
            canon.append(forme)
            index.append(position)
    if canon and canon[-1] == " ":
        canon.pop()
        index.pop()  # un espace de queue ne peut jamais porter un match
    return "".join(canon), index


def canoniser(texte: str) -> str:
    """Forme de recherche d'un texte ou d'un libelle. Sans table d'index."""
    return _canoniser(texte)[0]


def est_recherchable(canonique: str) -> bool:
    """Un libelle est cherchable s'il contient au moins un caractere
    alphanumerique. Un libelle fait uniquement de ponctuation (« – », « ( ) »)
    ne doit pas etre recherche : il trouverait le premier tiret du document et
    decalerait tout le decoupage sans lever la moindre erreur."""
    return any(caractere in _ALPHANUMERIQUES for caractere in canonique)


def _lire_signets(reader: PdfReader) -> list[tuple[str, int]]:
    """Signets PDF dans l'ordre du document. Certains lecteurs exposent une
    liste imbriquee pour les entrees de niveau 2 : on l'aplatit en gardant
    l'ordre de lecture."""
    resultat: list[tuple[str, int]] = []

    def parcourir(entrees: list) -> None:
        for entree in entrees:
            if isinstance(entree, list):
                parcourir(entree)
                continue
            try:
                titre = entree.title
                page = reader.get_destination_page_number(entree)
            except Exception:  # noqa: BLE001 -- un signet illisible ne doit pas
                continue      # faire echouer l'extraction entiere
            if titre:
                resultat.append((str(titre), int(page)))

    try:
        parcourir(list(reader.outline))
    except Exception as exc:  # noqa: BLE001
        raise ExtractionPdfError(f"Signets PDF illisibles : {exc}") from exc
    return resultat


def extraire(pdf: bytes) -> ExtractionPdf:
    """`pdf` = octets du PDF. Ne leve que si le PDF est illisible.

    Le PDF est lu, jamais l'entete : un contenu chiffre donne 0 page, pas une
    exception, et l'appelant doit pouvoir le rapporter comme un document non
    analysable plutot que comme une panne.
    """
    try:
        reader = PdfReader(BytesIO(pdf))
        pages = [(page.extract_text() or "") for page in reader.pages]
    except Exception as exc:  # noqa: BLE001
        raise ExtractionPdfError(f"Lecture du PDF impossible : {exc}") from exc

    if not pages:
        raise ExtractionPdfError("PDF sans page lisible (chiffre, vide ou image seule).")

    texte = "\n".join(pages)
    texte_canonique, index = _canoniser(texte)
    ancres = [
        AncresPdf(libelle=libelle, page=page, ordre=ordre)
        for ordre, (libelle, page) in enumerate(_lire_signets(reader))
    ]
    return ExtractionPdf(
        texte=texte,
        texte_canonique=texte_canonique,
        index_canonique=index,
        pages=pages,
        ancres=ancres,
    )
