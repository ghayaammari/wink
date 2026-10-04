"""Le pont entre un bloc du document et les valeurs qu'il contient.

## Le probleme

`bloc_splitter` sait qu'il y a un bloc à la page 3 et à quoi il ressemble.
`hierarchie_builder` sait que ce bloc est l'article 7. Mais un contrôle doit
savoir **quelles valeurs l'entrepreneur a saisies dedans** pour le comparer à
son profil -- et cette information n'est ni dans le PDF (il n'y a que le texte
imprimé) ni dans le gabarit (qui décrit le modèle, pas le document).

Elle est dans `document_generation_variable_values` : l'instantané figé au
moment de la génération, avec pour chaque champ le `code_section`, le nom de la
variable, la valeur, et si c'est l'humain qui l'a saisie ou le moteur qui l'a
déduite.

## Pourquoi ne pas relire la session de rédaction

La session a été modifiée après la génération sur le premier document examiné
(voir `constat-pdf-reel.md` § 7) : rejouer le parcours ne redonne pas le
document. L'instantané figé, lui, ne bouge plus. Et il est rattaché à
`document_version_id`, donc chaque version garde le sien.

## Le pont

```
bloc (code_section = titre_article_7)
   └─ articles_par_section()  -- fonction du gabarit, déjà écrite, pure
        -> article 7
             └─ toutes les sections de l'article 7
                  └─ valeurs figees de ces sections
```

`articles_par_section` déduit l'appartenance d'une section à un article par
l'ordre du squelette : chaque section suit le dernier `titre_article_N`
rencontré. Aucune session, aucun rendu, aucun appel LLM.
"""
from __future__ import annotations

from dataclasses import dataclass

from agents.shared.document_processing.document_instance.instance import InstanceDocument
from backend.entrepreneur.models.document_generation_variable_value import (
    DocumentGenerationVariableValue,
)
from backend.shared.knowledge_base.models.document_template import DocumentTemplate
from backend.shared.knowledge_base.models.legal_texts import LegalText  # noqa: F401
from backend.entrepreneur.services.statuts_sas_resolvers import articles_par_section


@dataclass
class ValeurFigee:
    """Une valeur, telle qu'elle a ete figee a la generation."""

    code_section: str
    nom_variable: str
    valeur: str | None
    type_variable: str = ""
    code_clause: str | None = None
    saisie_manuellement: bool = True
    """false = deduite par le moteur (donnee de projet, reference croisee).
    Distingue une decision de l'entrepreneur d'une consequence du modele --
    donc la legitimite d'une anomalie qui porte dessus."""

    @property
    def est_vide(self) -> bool:
        return self.valeur is None or not str(self.valeur).strip()


class PontValeurs:
    """Index des valeurs figées d'une version, et jointure vers les blocs.

    Construit en trois lectures, jamais une par bloc : un document de 25
    articles ferait 75 requetes avec une jointure par bloc.
    """

    def __init__(self, db, instance: InstanceDocument) -> None:
        self.instance = instance

        self.sections = (
            db.query(DocumentTemplate)
            .filter(DocumentTemplate.document_type == instance.document_type)
            .order_by(DocumentTemplate.ordre)
            .all()
        )
        self.par_code_section = {s.code_section: s for s in self.sections}
        # `articles_par_section` lit `SECTIONS_HORS_ARTICLE`, qui est un
        # dictionnaire de sections hors article (la cloture des statuts). Il
        # s'applique donc aussi a un pacte : le pseudo-article "cloture" ne
        # doit pas se retrouver rattache au dernier article.
        self.article_de = articles_par_section(self.sections)

        self.sections_de_article: dict[str, set[str]] = {}
        for code_section, article in self.article_de.items():
            if article:
                self.sections_de_article.setdefault(article, set()).add(code_section)

        self.par_version = (
            db.query(DocumentGenerationVariableValue)
            .filter(DocumentGenerationVariableValue.document_version_id == instance.document_version_id)
            .all()
        )
        self.valeurs_par_section: dict[str, list[ValeurFigee]] = {}
        self.valeurs_par_clause: dict[str, list[ValeurFigee]] = {}
        for ligne in self.par_version:
            figee = ValeurFigee(
                code_section=ligne.code_section,
                nom_variable=ligne.nom_variable,
                valeur=ligne.valeur,
                type_variable=ligne.type_variable or "",
                code_clause=ligne.code_clause,
                saisie_manuellement=bool(ligne.saisie_manuellement),
            )
            self.valeurs_par_section.setdefault(ligne.code_section, []).append(figee)
            if ligne.code_clause:
                self.valeurs_par_clause.setdefault(ligne.code_clause, []).append(figee)

    # -------------------------------------------------------------- jointure

    # La cloture est un pseudo-article : `SECTIONS_HORS_ARTICLE` la sort du
    # dernier article, et `numeroter_blocs` met son titre a `None` (il
    # s'imprimait en double). Elle n'a donc AUCUNE ancre dans le PDF, et son
    # texte -- quand il y en a -- se retrouve dans le dernier bloc, dont le
    # decoupage ne s'arrete qu'a l'ancre suivante.
    #
    # Consequence mesuree : sur le premier document examine, les 4 valeurs
    # de `cloture_fait_a_signature` (lieu, date, nombre d'exemplaires,
    # signatures) n'etaient rattachees a aucun bloc. Sans cette regle, un
    # controle sur la date de signature ne verrait rien -- alors que la
    # valeur est bien dans le document et lisible par l'utilisateur.
    PSEUDO_ARTICLE_CLOTURE = "cloture"

    def _sections_candidates(self, bloc) -> list[str]:
        """Les sections du gabarit qui portent le titre de ce bloc.

        Utilise quand le bloc n'a pas ete rattache parce que plusieurs
        sections portent le meme titre -- le cas mesure du preambule du
        pacte, qui existe en deux versions (avec et sans investisseurs).
        """
        if not bloc.titre:
            return []
        return [
            s.code_section
            for s in self.sections
            if (s.titre_affiche or "").strip() == bloc.titre.strip()
        ]

    def resoudre_ambiguite(self, bloc) -> str | None:
        """ tranche un bloc ambiguous par l'instantane fige, pas par ressemblance.

        Le preambule du pacte existe en deux versions qui portent le meme
        titre, et le PDF ne dit pas laquelle : le bloc est donc marque
        ambigu et volontairement non rattache (c'est la regle « jamais deviner »).

        Mais l'instantane fige, lui, **tranche exactement** : il n'enregistre
        que les sections qui ont reellement produit du contenu a la generation.
        Si `preambule_avec_investisseurs` est present et
        `preambule_sans_investisseurs` absent, c'est que le document utilise
        le premier.

        Ce n'est donc pas une analogie : c'est une preuve, et elle vient de la
        seule source qui, elle, ne derive pas.
        """
        if bloc.code_section is not None:
            return bloc.code_section
        candidates = self._sections_candidates(bloc)
        if len(candidates) < 2:
            return None
        avec_valeurs = [c for c in candidates if self.valeurs_par_section.get(c)]
        if len(avec_valeurs) == 1:
            return avec_valeurs[0]
        return None

    def sections_du_bloc(self, code_section: str | None, est_dernier: bool = False) -> set[str]:
        """Toutes les sections dont les valeurs appartiennent a ce bloc.

        Un bloc d'article (`titre_article_7`) couvre toutes les sections de
        l'article. Un bloc qui est deja une section de contenu (`apports`) ne
        couvre que lui-meme.
        """
        sections: set[str] = set()
        if code_section and code_section.startswith("titre_article_"):
            article = self.article_de.get(code_section)
            sections |= self.sections_de_article.get(article or "", set())
        elif code_section:
            sections.add(code_section)
        if est_dernier:
            sections |= self.sections_de_article.get(self.PSEUDO_ARTICLE_CLOTURE, set())
        return sections

    def valeurs_du_bloc(self, bloc) -> list[ValeurFigee]:
        """Les valeurs figées lisibles dans ce bloc, sans doublon."""
        trouvees: dict[tuple[str, str], ValeurFigee] = {}
        dernier = bloc is self.instance.blocs[-1] if self.instance.blocs else False
        code_section = bloc.code_section or self.resoudre_ambiguite(bloc)
        for section in self.sections_du_bloc(code_section, est_dernier=dernier):
            for figee in self.valeurs_par_section.get(section, []):
                trouvees[(figee.code_section, figee.nom_variable)] = figee
        # Un bloc de clause rattache a un `code_clause` mais pas a une section
        # (variante retenue, dont la section proprietaire n'est pas deductible
        # sans les reponses) : la clause suffit a trouver ses valeurs.
        if bloc.code_clause:
            for figee in self.valeurs_par_clause.get(bloc.code_clause, []):
                trouvees[(figee.code_section, figee.nom_variable)] = figee
        return list(trouvees.values())

    def indexer_par_bloc(self) -> dict[int, list[ValeurFigee]]:
        """`{ordre du bloc: valeurs}` sur tout le document."""
        return {bloc.ordre: self.valeurs_du_bloc(bloc) for bloc in self.instance.blocs}

    def sections_presentes(self) -> set[str]:
        """Les sections dont le contenu se trouve dans ce document.

        C'est LA question que C-02 doit poser avant de signaler une section
        obligatoire vide : une section obligatoire n'a de sens que si son
        article a ete imprime. Le gabarit contient 29 ancres de statuts et un
        PDF reel n'en imprime que 16 — les articles que l'entrepreneur a
        decoches sont des sections obligatoires legitimement absentes, et les
        signaler serait un bruit de fond.

        Cette notion vient du meme endroit que la jointure des valeurs, donc
        elle est deja verifiee sur les 16 documents du coffre-fort.
        """
        presentes: set[str] = set()
        blocs = self.instance.blocs
        for i, bloc in enumerate(blocs):
            presentes |= self.sections_du_bloc(
                bloc.code_section, est_dernier=(i == len(blocs) - 1)
            )
        return presentes

    def valeurs_de_section(self, code_section: str) -> list[ValeurFigee]:
        return list(self.valeurs_par_section.get(code_section, []))

    # -------------------------------------------------------------- couverture

    def couverture(self) -> dict[str, int]:
        """Ce que la table figee reellement contient, et ce que les blocs
        atteignent. Un ecart entre les deux est un signal : soit des valeurs
        existent sans etre rattachees a un bloc, soit l'inverse."""
        index = self.indexer_par_bloc()
        atteintes = {
            (v.code_section, v.nom_variable) for valeurs in index.values() for v in valeurs
        }
        total = {
            (v.code_section, v.nom_variable) for valeurs in self.valeurs_par_section.values() for v in valeurs
        }
        return {
            "lignes_figees": len(self.par_version),
            "sections_figees": len(self.valeurs_par_section),
            "valeurs_atteignables": len(atteintes),
            "valeurs_non_rattachees": len(total - atteintes),
        }
