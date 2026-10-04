"""Le contexte de l'audit : ce qu'un contrôle a sous la main.

## Un agent qui ne lit jamais la base

Même séparation que `document_generation_validation` : le backend lit tout une
fois, construit ce contexte, et l'agent ne fait que le lire. Un contrôle se
teste alors avec un contexte fabriqué à la main, sans base.

## Trois sources, trois états

C'est la distinction la plus importante de ce chantier, et elle est mesurée :

| Source | État au moment de l'audit | Fiable ? |
|---|---|---|
| `InstanceDocument` (PDF + gabarit) | figé à la génération | **oui** |
| `document_generation_variable_values` | figé à la génération | **oui** |
| `session.reponses` (rejouée) | **modifiée** depuis la génération | **non** |
| `project_legal_profiles` et tables projet | **vivantes** | oui, et c'est voulu |

Le profil est lu **vivant**, et c'est délibéré : l'écart entre un document figé
et un profil modifié est précisément l'anomalie à trouver. Si on lisait le profil
figé, on ne verrait jamais rien.

L'écart entre ces deux sources **n'est pas un bug à corriger, c'est le signal**.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from agents.document_audit_agent.valeurs_document import PontValeurs, ValeurFigee
from agents.shared.document_processing.document_instance.instance import InstanceDocument


@dataclass
class ProfilEntrepreneur:
    """L'état VIVANT du projet. C'est la référence de comparaison."""

    project_id: str | None = None
    legal_name: str | None = None
    legal_form: str | None = None
    registered_address: str | None = None
    registered_city: str | None = None
    registration_date: date | None = None
    siren: str | None = None
    """Le SIREN. Sert au depot, donc a comparer au document comme le reste --
    a un controle qui lit un attribut inexistant le trouve silencieusement a
    None et produit un « non comparable » sur chaque dossier."""
    capital_social: Decimal | None = None
    nombre_actions: int | None = None
    valeur_nominale: Decimal | None = None
    # (nom, pourcentage de capital, type d'apport, est Partie au pacte)
    associes: list[tuple[str, Decimal | None, str | None, bool]] = field(default_factory=list)
    # (role, nom, duree des fonctions)
    dirigeants: list[tuple[str, str | None, str | None]] = field(default_factory=list)
    representants: list[str] = field(default_factory=list)
    """Les personnes designees comme representant legal d'un associe ou d'un
    dirigeant.

    Indispensable : le document ecrit « Logo life, representee par Ali be anli »
    et le projet enregistre « Logo life » avec `representant_nom = 'be anli'`.
    Sans cette liste, C-05 concluait que le signataire etait inconnu du projet
    sur les six statuts du coffre-fort — un faux signalement repeté."""

    def nom_associes(self) -> set[str]:
        return {nom.strip().lower() for nom, _p, _t, _pacte in self.associes if nom}

    def nom_dirigeants(self) -> set[str]:
        return {nom.strip().lower() for _role, nom, _d in self.dirigeants if nom}


# Les comportements de section qui doivent produire une valeur.
#
# Mesuré sur le gabarit réel : `texte_statique` (40 sections obligatoires) est du
# texte figé — il n'a rien à produire, et le demander produirait 40 faux
# signalements. Les trois autres portent une donnée à remplir.
COMPORTEMENTS_AVEC_VALEUR = frozenset(
    {"mention_obligatoire", "variante_obligatoire", "donnee_projet"}
)


@dataclass
class SectionGabarit:
    """Ce que le modèle attend d'une section. Figé, comme le gabarit lui-même."""

    code_section: str
    comportement: str
    obligatoire: bool
    titre: str
    article: str | None

    @property
    def attend_une_valeur(self) -> bool:
        return self.obligatoire and self.comportement in COMPORTEMENTS_AVEC_VALEUR


@dataclass
class BlocAudite:
    """Un bloc du document, enrichi de ce que l'audit sait sur lui."""

    ordre: int
    libelle: str
    type_bloc: str
    titre: str
    texte: str
    page_debut: int | None
    code_section: str | None
    code_clause: str | None
    article_reference: str | None
    numero_affiche: str | None
    valeurs: list[ValeurFigee] = field(default_factory=list)

    def valeur(self, nom_variable: str) -> ValeurFigee | None:
        for figee in self.valeurs:
            if figee.nom_variable == nom_variable:
                return figee
        return None

    def valeurs_texte(self) -> dict[str, str]:
        return {v.nom_variable: (v.valeur or "") for v in self.valeurs}

    def nom_premier(self) -> str:
        return self.code_clause or self.code_section or self.titre or f"bloc {self.ordre}"


@dataclass
class ContexteAudit:
    document_version_id: str
    document_type: str
    version_number: int | None
    instance: InstanceDocument
    blocs: list[BlocAudite] = field(default_factory=list)
    profil: ProfilEntrepreneur = field(default_factory=ProfilEntrepreneur)
    gabarit: dict[str, SectionGabarit] = field(default_factory=dict)
    """Le modèle, indexé par section. Figé, comme le document lui-même."""
    sections_presentes: set[str] = field(default_factory=set)
    """Les sections dont le contenu se trouve dans CE document — donc, par
    construction, celles dont l'article a été imprimé. Une section obligatoire
    absente d'ici n'est pas un défaut : l'entrepreneur a pu décocher l'article,
    et le gabarit contient 29 ancres de statuts quand un PDF réel n'en imprime
    que 16."""
    valeurs_par_section: dict[str, list[ValeurFigee]] = field(default_factory=dict)
    clauses: dict[str, object] = field(default_factory=dict)
    """Les clauses retenues, indexées par `code_clause`. Vient de
    `contract_clause_library`, donc du **modèle** et non de la session — c'est ce
    qui rend l'adaptateur possible. `object` en annotation pour que l'agent
    n'importe pas la classe d'un autre agent : il ne fait que la transmettre."""
    obligations: list[dict] = field(default_factory=list)
    """Les lignes de `obligations_documentaire` pour ce type de document. Vide
    aujourd'hui : la collecte est la phase 4. Un controle qui ne trouve rien a
    énumérer doit le DIRE, pas passer pour « tout est en ordre »."""

    # ---------------------------------------------------------------- acces

    def bloc(self, code_section: str | None) -> BlocAudite | None:
        return next((b for b in self.blocs if b.code_section == code_section), None)

    def section(self, code_section: str) -> SectionGabarit | None:
        return self.gabarit.get(code_section)

    def est_dans_le_document(self, code_section: str) -> bool:
        return code_section in self.sections_presentes

    def valeurs_de_section(self, code_section: str) -> list[ValeurFigee]:
        return self.valeurs_par_section.get(code_section, [])

    def sections_a_verifier(self) -> list[SectionGabarit]:
        """Les sections obligatoires qui doivent produire une valeur ET dont
        l'article est imprimé.

        Les deux conditions sont indispensables : sans la première, on demanderait
        une valeur à du texte figé ; sans la seconde, on signalerait des articles
        que l'entrepreneur a volontairement retirés.
        """
        return [
            section
            for code, section in self.gabarit.items()
            if section.attend_une_valeur and code in self.sections_presentes
        ]

    def blocs_par_article(self, article: str) -> list[BlocAudite]:
        return [b for b in self.blocs if b.article_reference == article]

    def texte_complet(self) -> str:
        return "\n".join(b.texte for b in self.blocs)

    def couverture(self) -> dict[str, int]:
        instance = self.instance.couverture()
        instance.update(
            {
                "blocs_audites": len(self.blocs),
                "valeurs_figees": sum(len(b.valeurs) for b in self.blocs),
                "obligations": len(self.obligations),
            }
        )
        return instance

    def resume(self) -> str:
        return (
            f"{self.document_type} v{self.version_number} -- "
            f"{len(self.blocs)} blocs, "
            f"{sum(len(b.valeurs) for b in self.blocs)} valeurs figées, "
            f"{len(self.obligations)} obligation(s), "
            f"capital profil {self.profil.capital_social}"
        )


def depuis_instance(db, instance: InstanceDocument, profil: ProfilEntrepreneur,
                    obligations: list[dict] | None = None, clauses: dict | None = None) -> ContexteAudit:
    """Construit le contexte. La SEULE fonction qui lit la base pour l'audit.

    Trois lectures au total, quel que soit le nombre de blocs : le gabarit, les
    valeurs figées, le profil. Une jointure par bloc ferait 75 requêtes sur un
    document de 25 articles.
    """
    pont = PontValeurs(db, instance)
    index = pont.indexer_par_bloc()
    blocs = [
        BlocAudite(
            ordre=bloc.ordre,
            libelle=bloc.libelle,
            type_bloc=bloc.type_bloc,
            titre=bloc.titre,
            texte=bloc.texte,
            page_debut=bloc.page_debut,
            code_section=bloc.code_section,
            code_clause=bloc.code_clause,
            article_reference=bloc.article_reference,
            numero_affiche=bloc.numero_affiche,
            valeurs=index.get(bloc.ordre, []),
        )
        for bloc in instance.blocs
    ]
    # Le gabarit, recopié dans des dataclasses figées : un contrôle ne doit pas
    # avoir accès au modèle SQLAlchemy, sinon il peut lire la base par accident
    # et la séparation agent/backend devient une intention au lieu d'un fait.
    gabarit = {
        section.code_section: SectionGabarit(
            code_section=section.code_section,
            comportement=section.comportement_section or "",
            obligatoire=bool(section.obligatoire),
            titre=section.titre_affiche or section.code_section,
            article=pont.article_de.get(section.code_section),
        )
        for section in pont.sections
    }
    return ContexteAudit(
        document_version_id=instance.document_version_id,
        document_type=instance.document_type,
        version_number=instance.version_number,
        instance=instance,
        blocs=blocs,
        profil=profil,
        gabarit=gabarit,
        sections_presentes=pont.sections_presentes(),
        valeurs_par_section=pont.valeurs_par_section,
        clauses=clauses or {},
        obligations=obligations or [],
    )
