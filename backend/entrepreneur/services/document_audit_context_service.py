"""Construit le `ContexteAudit` depuis la base. Le seul point de lecture.

Séparation déjà en place dans le projet : `document_generation_validation` ne lit
jamais la base, son service backend lui passe un contexte. Ici, tout tient dans
`charger_contexte()`, appelé par la future route d'audit.

Ce qui est lu, et dans quel état :

- **l'instance du document** : PDF + gabarit, figés (`document_instance_service`) ;
- **les valeurs figées** : `document_generation_variable_values`, figées ;
- **le profil** : lu VIVANT, et c'est voulu. L'écart entre un document figé et
  un profil modifié est exactement l'anomalie à trouver ; lire le profil figé
  ne révélerait jamais rien ;
- **les règles de conflit** : `regles_conflict` (C-11), 4 lignes, même principe :
  vide = non alimentée, et C-11 le dit ;
- **les obligations documentaires** : `obligations_documentaire`, vide tant que
  la phase 4 n'a pas collecté les checklists. Volontairement **non simulé** :
  un contrôle de complétude sans données doit le dire, pas passer pour
  « tout est en ordre ».

Trois lectures au total, quel que soit le nombre de blocs.
"""
from __future__ import annotations

from decimal import Decimal

from agents.document_audit_agent.contexte_audit import (
    ContexteAudit,
    ProfilEntrepreneur,
    champs_vivants_officier_pm,
    depuis_instance,
)
from agents.shared.document_processing.document_instance.instance import InstanceDocument
from backend.entrepreneur.models.company_officer import CompanyOfficer
from backend.entrepreneur.models.project_associate import ProjectAssociate
from backend.entrepreneur.models.project_legal_profile import ProjectLegalProfile
from backend.shared.knowledge_base.models.obligation_documentaire import (
    ObligationDocumentaire,
)
from backend.shared.knowledge_base.models.regle_conflict import CODES_REGLE_CONFLICT, RegleConflict


def _decimal(valeur) -> Decimal | None:
    if valeur is None:
        return None
    try:
        return Decimal(str(valeur))
    except (ArithmeticError, ValueError):
        return None


def _nom_representant(*colonnes) -> str | None:
    """Le nom du représentant légal, reconstitué depuis les colonnes du modèle.

    `representant_prenom` + `representant_nom`, dans cet ordre : c'est
    l'ordre d'écriture français, et c'est aussi celui qu'emploie le document
    (« Logo life, représentée par Ali be anli »).
    """
    morceaux = [str(c).strip() for c in colonnes if c and str(c).strip()]
    return " ".join(morceaux) if morceaux else None


def charger_profil(db, project_id) -> ProfilEntrepreneur:
    """L'état vivant du projet. Lecture seule, 3 requêtes."""
    profil = ProfilEntrepreneur(project_id=str(project_id))

    legal = (
        db.query(ProjectLegalProfile)
        .filter(ProjectLegalProfile.project_id == project_id)
        .first()
    )
    if legal is not None:
        profil.legal_name = legal.legal_name
        profil.legal_form = legal.legal_form
        profil.registered_address = legal.registered_address
        profil.registered_city = getattr(legal, "lieu_immatriculation", None)
        profil.registration_date = legal.registration_date
        profil.siren = legal.siren
        profil.capital_social = _decimal(legal.capital_social)
        profil.nombre_actions = legal.nombre_actions
        profil.valeur_nominale = _decimal(legal.valeur_nominale)
        profil.objet_social = legal.objet_social
        profil.duree_societe = legal.duree_societe
        profil.sigle = legal.sigle
        profil.raison_d_etre = legal.raison_d_etre
        profil.objectifs_ess = legal.objectifs_ess

    for associe in (
        db.query(ProjectAssociate)
        .filter(ProjectAssociate.project_id == project_id)
        .order_by(ProjectAssociate.created_at)
        .all()
    ):
        profil.associes.append(
            (
                associe.nom_complet or "",
                _decimal(associe.pourcentage_capital),
                associe.type_apport,
                bool(associe.est_partie_au_pacte_fondateurs),
            )
        )
        representant = _nom_representant(
            getattr(associe, "representant_prenom", None), associe.representant_nom
        )
        if representant:
            profil.representants.append(representant)
        profil.associes_details.append(
            {
                "noms": [n for n in (associe.nom_complet, associe.denomination_sociale) if n],
                "type_personne": associe.type_personne,
                "date_naissance": associe.date_naissance,
                "lieu_naissance": associe.lieu_naissance,
                "adresse": associe.adresse,
                "situation_et_regime_matrimonial": associe.situation_et_regime_matrimonial,
                "type_societe": associe.type_societe,
                "capital_social": _decimal(associe.capital_social),
                "siege_social": associe.siege_social,
                "lieu_immatriculation": associe.lieu_immatriculation,
                "numero_siren": associe.numero_siren,
                # Comme le générateur : prénom ET nom, sinon « non renseigné ».
                "representant": (
                    f"{associe.representant_prenom} {associe.representant_nom}"
                    if associe.representant_prenom and associe.representant_nom
                    else None
                ),
                "representant_qualite": associe.representant_qualite,
            }
        )

    premiers_par_role: dict[str, CompanyOfficer] = {}
    for dirigeant in (
        db.query(CompanyOfficer)
        .filter(CompanyOfficer.project_id == project_id)
        .order_by(CompanyOfficer.created_at)
        .all()
    ):
        # « Premier » mandat d'un rôle, par ordre de création : la même
        # convention que le générateur (`_premier_officier`).
        premiers_par_role.setdefault(dirigeant.role, dirigeant)
        profil.dirigeants.append(
            (dirigeant.role, dirigeant.nom_complet, dirigeant.duree_fonctions)
        )
        representant = _nom_representant(
            dirigeant.representant_prenom, dirigeant.representant_nom
        )
        if representant:
            profil.representants.append(representant)

    president = premiers_par_role.get("president")
    if president is not None:
        associe = None
        if president.associate_id is not None:
            associe = (
                db.query(ProjectAssociate)
                .filter(ProjectAssociate.id == president.associate_id)
                .first()
            )
            if associe is None:
                president = None  # donnée corrompue : le générateur ne résout rien non plus
    if president is not None:
        vivantes = champs_vivants_officier_pm(president, associe)
        if vivantes is not None:
            profil.officiers_pm["president"] = vivantes
    return profil


def charger_obligations(db, document_type: str) -> list[dict]:
    """La checklist légale de ce type de document (vide pour un pacte)."""
    lignes = (
        db.query(ObligationDocumentaire)
        .filter(ObligationDocumentaire.document_type == document_type)
        .order_by(ObligationDocumentaire.created_at, ObligationDocumentaire.obligation)
        .all()
    )
    return [
        {"obligation": ligne.obligation, "base_legale": ligne.base_legale}
        for ligne in lignes
    ]


def charger_regles_conflict(db) -> list[dict]:
    """Les règles d'interprétation entre clauses (C-11), indépendantes du type de
    document : quelques lignes, lues en une requête.

    Triées dans l'ordre de `CODES_REGLE_CONFLICT`, pas par date de création : le
    prompt de C-11 les énumère, et un ordre qui change d'un audit à l'autre
    changerait la réponse du modèle (reproductibilité, 1-P.1). Un code inconnu de
    la liste (ligne ajoutée à la main en base) passe en dernier, trié par nom."""
    ordre = {code: i for i, code in enumerate(CODES_REGLE_CONFLICT)}
    lignes = sorted(
        db.query(RegleConflict).all(),
        key=lambda ligne: (ordre.get(ligne.code_regle, len(ordre)), ligne.code_regle),
    )
    return [
        {
            "code_regle": ligne.code_regle,
            "description_regle": ligne.description_regle,
            "exemple": ligne.exemple,
            "base_legale": ligne.base_legale,
        }
        for ligne in lignes
    ]


def charger_clauses(db, document_type: str, codes_clause: set[str]) -> dict:
    """Les clauses retenues dans CE document, indexées par `code_clause`.

    Elles viennent de `contract_clause_library`, donc du **modèle** — jamais de
    la session. C'est tout ce qui rend l'adaptateur vers
    `document_generation_validation` possible : les 7 contrôles existants
    demandent `contexte.clauses[...].variables_requises` et `.texte_clause`, et
    ces deux-là sont dans le modèle, pas dans les réponses de l'entrepreneur.

    Les `criteres_llm` sont repris de la même façon que par le service de
    validation, avec le même filtre : un critère que le code sait vérifier par
    lui-même n'est pas réservé au LLM.
    """
    if not codes_clause:
        return {}
    from agents.document_generation_validation.contexte import ClauseContexte
    from agents.document_generation_validation.tools.commun.controle_juridique_attente import (
        CLE_EN_ATTENTE,
    )
    from backend.entrepreneur.services.statuts_sas_regles_validite import (
        critere_verifiable_par_code,
    )
    from backend.shared.knowledge_base.models.contract_clause_library import (
        ContractClauseLibrary,
    )
    from backend.shared.knowledge_base.services.clause_validity_criteria_service import (
        list_for_clause,
    )

    lignes = (
        db.query(ContractClauseLibrary)
        .filter(
            ContractClauseLibrary.document_type == document_type,
            ContractClauseLibrary.code_clause.in_(codes_clause),
        )
        .all()
    )
    return {
        ligne.code_clause: ClauseContexte(
            code_clause=ligne.code_clause,
            titre_clause=ligne.titre_clause,
            texte_clause=ligne.texte_clause or "",
            variables_requises=ligne.variables_requises or [],
            criteres_llm=[
                {
                    "description_critere": critere.description_critere,
                    "base_legale": critere.base_legale,
                    "valeur_limite": critere.valeur_limite,
                }
                for critere in list_for_clause(db, clause_library_id=ligne.id)
                if not critere_verifiable_par_code({"valeur_limite": critere.valeur_limite})
            ],
        )
        for ligne in lignes
    }


def charger_contexte(db, instance: InstanceDocument) -> ContexteAudit:
    """Le contexte complet d'un audit. Ne leve pas : un document non analysable
    doit etre rapporte comme tel par l'appelant, pas faire echouer la lecture."""
    from backend.entrepreneur.models.document import Document

    ligne = db.query(Document).filter(Document.id == instance.document_id).first()
    project_id = ligne.project_id if ligne is not None else None
    profil = (
        charger_profil(db, project_id)
        if project_id is not None
        else ProfilEntrepreneur()
    )
    from agents.document_audit_agent.valeurs_document import PontValeurs

    pont = PontValeurs(db, instance)
    codes_clause = {v.code_clause for v in pont.par_version if v.code_clause}
    return depuis_instance(
        db,
        instance,
        profil,
        obligations=charger_obligations(db, instance.document_type),
        regles_conflict=charger_regles_conflict(db),
        clauses=charger_clauses(db, instance.document_type, codes_clause),
    )
