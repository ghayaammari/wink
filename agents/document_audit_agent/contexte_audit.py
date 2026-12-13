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
from typing import Callable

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
    objet_social: str | None = None
    duree_societe: int | None = None
    sigle: str | None = None
    raison_d_etre: str | None = None
    objectifs_ess: str | None = None
    # (nom, pourcentage de capital, type d'apport, est Partie au pacte)
    associes: list[tuple[str, Decimal | None, str | None, bool]] = field(default_factory=list)
    associes_details: list[dict] = field(default_factory=list)
    """Les champs personnels VIVANTS de chaque associé, pour C-05 (comparaison
    avec l'en-tête imprimé). Un dict par associé : `noms` (nom_complet,
    dénomination), `type_personne`, puis selon le type `date_naissance` (date),
    `lieu_naissance`, `adresse`, `situation_et_regime_matrimonial` ou
    `type_societe`, `capital_social`, `siege_social`, `lieu_immatriculation`,
    `numero_siren`, `representant` ("prénom nom", `None` si l'un manque comme
    chez le générateur), `representant_qualite`. Liste à part de `associes` :
    ce tuple à 4 champs sert déjà à trois contrôles, on ne le change pas."""
    # (role, nom, duree des fonctions)
    dirigeants: list[tuple[str, str | None, str | None]] = field(default_factory=list)
    officiers_pm: dict[str, dict] = field(default_factory=dict)
    """Les données VIVANTES du mandataire personne morale, par rôle (aujourd'hui
    `president` seulement) : `{denomination_sociale, forme_juridique,
    capital_social, siege_social, siren, representant, adresse}`. Vide si le
    mandat n'existe pas ou n'est pas tenu par une personne morale. Voir
    `champs_vivants_officier_pm`."""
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


def champs_vivants_officier_pm(officier, associe=None) -> dict | None:
    """Les valeurs VIVANTES d'un mandataire personne morale, lues comme le
    générateur les lit (`_resoudre_variables_officiers_pm_statuts`).

    Anti-redondance : si le mandataire est lui-même un associé (`associe`
    fourni), ses champs vivent sur `project_associates`, pas sur
    `company_officers`. Le représentant, lui, n'existe que sur le mandat. Comparer
    au mauvais endroit produirait une fausse divergence sur chaque dossier où le
    président est aussi associé.

    `associe` fourni mais pas une personne morale : `None` (incohérence de
    données, le générateur ne résout rien non plus). Duck-typé : aucun import de
    modèle, l'agent ne lit jamais la base.
    """
    if associe is not None and getattr(associe, "type_personne", None) != "personne_morale":
        return None
    source = associe if associe is not None else officier
    prenom = getattr(officier, "representant_prenom", None) or ""
    nom = getattr(officier, "representant_nom", None) or ""
    return {
        # Mêmes colonnes que le générateur : une colonne absente de `source`
        # (ex. `forme_juridique` sur un associé) vaut `None`, comme chez lui.
        "denomination_sociale": getattr(source, "denomination_sociale", None),
        "forme_juridique": getattr(source, "forme_juridique", None),
        "capital_social": getattr(source, "capital_social", None),
        "siege_social": getattr(source, "siege_social", None),
        "siren": getattr(source, "siren", None),
        "representant": f"{prenom} {nom}".strip() or None,
        "adresse": getattr(source, "adresse", None),
    }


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

    def valeurs_nommees(self, noms: tuple[str, ...], *, suffixe: bool = False) -> list[ValeurFigee]:
        """Toutes les valeurs figées de ce bloc dont le nom est dans `noms`.

        `suffixe=True` accepte le suffixe `#N` des variables répétées par
        associé (`valeur_nominale#2` est bien `valeur_nominale`). Sans lui, la
        correspondance est exacte : `nombre_actions` (le total de l'Article 6)
        n'est pas `nombre_actions#1` (le calcul propre à un associé).
        """
        return [
            f for f in self.valeurs
            if (f.nom_variable.split("#", 1)[0] if suffixe else f.nom_variable) in noms
        ]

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
    appel_llm: Callable[[str, str], str] | None = None
    """Le client LLM, INJECTÉ par le backend (jamais importé par l'agent). `None`
    : les contrôles LLM (C-01, C-11) ne s'exécutent pas et le disent."""
    cache_llm: object | None = None
    """Un `CacheJugements` (voir `llm_commun`) : relire plutôt que rappeler le
    modèle garantit qu'un même document donne le même rapport (1-P.1)."""
    obligations: list[dict] = field(default_factory=list)
    """Les lignes de `obligations_documentaire` pour ce type de document. Vide
    aujourd'hui : la collecte est la phase 4. Un controle qui ne trouve rien a
    énumérer doit le DIRE, pas passer pour « tout est en ordre »."""
    regles_conflict: list[dict] = field(default_factory=list)
    """Les lignes de `regles_conflict` (C-11) : `code_regle`, `description_regle`,
    `exemple`, `base_legale` (None pour un principe de doctrine). Dans l'ordre
    fixe de `CODES_REGLE_CONFLICT`, pour que le prompt soit identique d'un audit
    à l'autre. Vide = table non alimentée : C-11 doit alors le DIRE, pas passer
    pour « aucune contradiction »."""

    details_controles: dict[str, str] = field(default_factory=dict)
    """`{code_controle: phrase}` posé PAR un contrôle LLM pendant son exécution, lu
    par le runner pour renseigner le détail de son entrée de périmètre. Sert à
    dire ce qui a été écarté sans devenir une anomalie (C-11 : « 2 rapprochements
    écartés comme complémentaires »). Le contrat `executer(...) -> list[Anomalie]`
    reste inchangé."""

    signaler_avancement: Callable[[int, int], None] | None = None
    """`(fait, total)` : posé par le runner LLM avant chaque contrôle, appelé par le
    contrôle après chaque lot. `None` = personne n'écoute (tests, usage hors backend).
    Les contrôles passent par `avancer`, qui ne lève jamais."""

    def avancer(self, fait: int, total: int) -> None:
        """Signale « `fait` lots sur `total` » à qui écoute. Ne lève jamais : un défaut
        d'affichage de la progression ne doit pas interrompre un contrôle."""
        if self.signaler_avancement is None:
            return
        try:
            self.signaler_avancement(fait, total)
        except Exception:  # noqa: BLE001
            pass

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
                "regles_conflict": len(self.regles_conflict),
            }
        )
        return instance

    def resume(self) -> str:
        return (
            f"{self.document_type} v{self.version_number} -- "
            f"{len(self.blocs)} blocs, "
            f"{sum(len(b.valeurs) for b in self.blocs)} valeurs figées, "
            f"{len(self.obligations)} obligation(s), "
            f"{len(self.regles_conflict)} règle(s) de conflit, "
            f"capital profil {self.profil.capital_social}"
        )


def depuis_instance(db, instance: InstanceDocument, profil: ProfilEntrepreneur,
                    obligations: list[dict] | None = None, clauses: dict | None = None,
                    regles_conflict: list[dict] | None = None) -> ContexteAudit:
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
        regles_conflict=regles_conflict or [],
    )
