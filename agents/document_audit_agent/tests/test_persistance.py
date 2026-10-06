"""Aller-retour contrat -> base, sur les 3 tables de la phase 0.

Lancer : python agents/document_audit_agent/tests/test_persistance.py

Verifie trois choses qu'aucun test sans base ne peut prouver :
1. les dataclasses `Anomalie` / `RapportAudit` se serialisent en base sans
   perte, et reviennent a l'identique ;
2. les contraintes CHECK de la base refusent bien une anomalie invalide, donc
   l'integrite ne tient pas au seul code applicatif ;
3. les regles de l'agent sont verifiees AVANT l'ecriture -- une anomalie qui
   viole une regle n'atteint jamais la table.

Le test cree ses lignes et les supprime : il ne laisse rien derriere lui.
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(RACINE / "backend" / ".env")

from sqlalchemy.exc import DBAPIError, IntegrityError  # noqa: E402

from agents.document_audit_agent.anomalie import (  # noqa: E402
    CONFIANCE_HAUTE,
    CIBLE_ARTICLE,
    GRAVITE_BLOQUANT,
    GRAVITE_IMPORTANT,
    GRAVITE_MINEUR,
    SOURCE_CODE,
    SOURCE_LLM,
    Anomalie,
)
from agents.document_audit_agent.rapport import (  # noqa: E402
    PERIMETRE_AVEC_ANOMALIES,
    PERIMETRE_NON_EFFECTUE,
    PERIMETRE_SANS_ANOMALIE,
    RAPPORT_PARTIEL,
    Perimetre,
    RapportAudit,
)
from backend.entrepreneur.models.document_audit import DocumentAudit  # noqa: E402
from backend.entrepreneur.models.document_audit_anomalie import DocumentAuditAnomalie  # noqa: E402
from backend.entrepreneur.models.document_version import DocumentVersion  # noqa: E402
from backend.shared.database import SessionLocal  # noqa: E402
from backend.shared.knowledge_base.models.obligation_documentaire import (  # noqa: E402
    ObligationDocumentaire,
)

# Une version reelle : les tables ont une cle etrangere, un UUID fantome ne
# suffit pas.
VERSION_ID = "24850f1b-9827-4416-a47a-6f2d3f573e68"


def anomalies_de_test() -> list[Anomalie]:
    return [
        Anomalie(
            code="capital_divergent",
            message_court="Capital different du profil",
            message="Le document indique 20 000 €, le profil indique 25 000 €.",
            gravite=GRAVITE_IMPORTANT,
            cible_type=CIBLE_ARTICLE,
            cible="titre_article_7",
            cible_libelle="Article 7 – Capital social",
            code_controle="C-03",
            famille="OBS",
            source=SOURCE_CODE,
            confiance=CONFIANCE_HAUTE,
            base_legale="C. com. L225-1",
            qui_intervient="entrepreneur",
            valeur_a_appliquer={
                "code_section": "capital_actions_ordinaires",
                "variable": "montant",
                "valeur": "20000.00",
            },
            notes=["valeur comparee au profil au 2026-09-27"],
        ),
        Anomalie(
            code="mention_obligatoire_absente",
            message_court="Mention du mandat du president absente",
            message="L'article 22 ne precise pas la duree du mandat du President.",
            gravite=GRAVITE_BLOQUANT,
            cible_type=CIBLE_ARTICLE,
            cible="titre_article_22",
            code_controle="C-01",
            famille="LEG",
            source=SOURCE_CODE,
            confiance=CONFIANCE_HAUTE,
        ),
        Anomalie(
            code="formulation_douteuse",
            message_court="Formulation a preciser",
            message="La clause laisse un pouvoir discretionnaire sans aucun critere.",
            gravite=GRAVITE_MINEUR,
            code_controle="C-09",
            famille="INT",
            source=SOURCE_LLM,
            confiance="moyenne",
            incertitude="jugement automatique sur le texte final",
            qui_intervient="avocat",
        ),
    ]


def test_aller_retour_contrat_base():
    db = SessionLocal()
    audit_id = None
    try:
        version = db.query(DocumentVersion).filter(DocumentVersion.id == VERSION_ID).first()
        if version is None:
            raise AssertionError(f"version de test absente : {VERSION_ID}")

        rapport = RapportAudit(document_version_id=VERSION_ID, document_type="statuts")
        rapport.perimetre = [
            Perimetre(code_controle="C-01", libelle="Mentions obligatoires",
                      statut=PERIMETRE_AVEC_ANOMALIES, nb_anomalies=1),
            Perimetre(code_controle="C-03", libelle="Capital du document",
                      statut=PERIMETRE_SANS_ANOMALIE),
            Perimetre(code_controle="C-11", libelle="Contradictions",
                      statut=PERIMETRE_NON_EFFECTUE, detail="quota LLM epuise"),
        ]
        anomalies = anomalies_de_test()
        rapport.anomalies = anomalies
        rapport.finaliser()
        assert rapport.statut == RAPPORT_PARTIEL, rapport.statut
        assert rapport.incoherences() == [], rapport.incoherences()

        # les regles sont verifiees AVANT l'ecriture : une anomalie invalide
        # n'atteint jamais la table
        for anomalie in anomalies:
            manquements = anomalie.incoherences()
            assert not manquements, f"{anomalie.code} : {manquements}"

        audit = DocumentAudit(
            document_version_id=VERSION_ID,
            document_type=rapport.document_type,
            statut=rapport.statut,
            perimetre=rapport.to_dict()["perimetre"],
            compteurs=rapport.compteurs(),
            duree_ms=1234,
            message_statut="1 controle non effectue : quota LLM epuise",
        )
        db.add(audit)
        db.flush()
        audit_id = audit.id
        db.commit()

        db.add_all([DocumentAuditAnomalie(audit_id=audit.id, **a.to_dict()) for a in anomalies])
        db.commit()

        # --- relecture ------------------------------------------------
        relu = db.query(DocumentAudit).filter(DocumentAudit.id == audit_id).one()
        lignes = (
            db.query(DocumentAuditAnomalie)
            .filter(DocumentAuditAnomalie.audit_id == audit_id)
            .order_by(DocumentAuditAnomalie.code)
            .all()
        )
        assert relu.statut == RAPPORT_PARTIEL, f"statut relu : {relu.statut!r}"
        assert str(relu.document_version_id) == VERSION_ID, (
            f"version relue : {relu.document_version_id!r}"
        )
        assert len(relu.perimetre) == 3, f"perimetre relu : {relu.perimetre}"
        non_effectues = [p for p in relu.perimetre if p["statut"] == PERIMETRE_NON_EFFECTUE]
        assert len(non_effectues) == 1 and non_effectues[0]["detail"], f"perimetre : {relu.perimetre}"
        assert relu.message_statut, "message_statut vide"

        assert len(lignes) == 3, f"{len(lignes)} lignes lues"
        par_code = {l.code: l for l in lignes}
        assert set(par_code) == {
            "capital_divergent", "mention_obligatoire_absente", "formulation_douteuse",
        }, f"codes lus : {sorted(par_code)}"

        capital = par_code["capital_divergent"]
        assert capital.gravite == GRAVITE_IMPORTANT, f"gravite : {capital.gravite!r}"
        assert capital.cible == "titre_article_7", f"cible : {capital.cible!r}"
        assert capital.cible_libelle == "Article 7 – Capital social", (
            f"le tiret du libelle n'a pas survi : {capital.cible_libelle!r}"
        )
        assert capital.base_legale == "C. com. L225-1", f"base legale : {capital.base_legale!r}"
        assert capital.valeur_a_appliquer["valeur"] == "20000.00", (
            f"JSONB non preserve : {capital.valeur_a_appliquer!r}"
        )
        assert capital.notes == ["valeur comparee au profil au 2026-09-27"], (
            f"notes : {capital.notes!r}"
        )
        assert capital.est_ouvrable, "une anomalie avec une cible article doit etre ouvrable"

        llm = par_code["formulation_douteuse"]
        assert llm.source == SOURCE_LLM, f"source : {llm.source!r}"
        assert llm.incertitude, "l'incertitude doit survivre au round-trip"
        assert not llm.est_ouvrable, "sans cible, l'anomalie n'est pas ouvrable"
    finally:
        db.rollback()
        if audit_id is not None:
            db.query(DocumentAuditAnomalie).filter(DocumentAuditAnomalie.audit_id == audit_id).delete()
            db.query(DocumentAudit).filter(DocumentAudit.id == audit_id).delete()
            db.commit()
        db.close()


def test_les_contraintes_de_la_base_refusent_une_anomalie_invalide():
    """L'integrite ne doit pas tenir au seul code applicatif : la base refuse
    aussi. C'est ce qui protege la table le jour ou un script ecrit directement."""
    db = SessionLocal()
    audit_id = None
    try:
        version = db.query(DocumentVersion).filter(DocumentVersion.id == VERSION_ID).first()
        if version is None:
            raise AssertionError(f"version de test absente : {VERSION_ID}")

        # Le parent est COMMITé avant de tester les contraintes de l'enfant :
        # un `rollback` sur un echec d'insertion annulerait aussi la creation du
        # rapport, et l'echec suivant serait une violation de cle etrangere --
        # un faux diagnostic.
        audit = DocumentAudit(
            document_version_id=VERSION_ID, document_type="statuts",
            perimetre=[], compteurs={},
        )
        db.add(audit)
        db.commit()
        audit_id = audit.id

        cas = {
            "gravite": dict(
                code="x", code_controle="C-01", famille="INT", cible_type="document", gravite="critique",
                message_court="x", message="x",
            ),
            "source": dict(
                code="x", code_controle="C-01", famille="INT", cible_type="document", gravite=GRAVITE_MINEUR,
                message_court="x", message="x", source="humain",
            ),
            "confiance": dict(
                code="x", code_controle="C-01", famille="INT", cible_type="document", gravite=GRAVITE_MINEUR,
                message_court="x", message="x", confiance="certaine",
            ),
            "statut": dict(
                code="x", code_controle="C-01", famille="INT", cible_type="document", gravite=GRAVITE_MINEUR,
                message_court="x", message="x", statut="resolu",
            ),
        }
        # Chaque cas ne viole QU'UNE colonne : `famille` est valide partout ailleurs,
        # sinon la base refuserait pour la mauvaise raison (NOT NULL) et le test
        # passerait sans prouver que la nomenclature est protégée.
        cas["famille"] = dict(
            code="x", code_controle="C-01", famille="XXX", cible_type="document",
            gravite=GRAVITE_MINEUR, message_court="x", message="x",
        )
        for nom, colonnes in cas.items():
            db.add(DocumentAuditAnomalie(audit_id=audit_id, **colonnes))
            try:
                db.flush()
            except (IntegrityError, DBAPIError):
                db.rollback()
                print(f"  OK    la base refuse {nom} hors nomenclature")
                continue
            raise AssertionError(f"la base a accepte {nom} = valeur hors nomenclature")

        # et l'unicite (audit_id, code, cible)
        commun = dict(code_controle="C-01", famille="INT", cible_type="document", gravite=GRAVITE_MINEUR,
                      message_court="x", message="x")
        db.add(DocumentAuditAnomalie(audit_id=audit_id, code="doublon", cible="doc", **commun))
        db.commit()
        db.add(DocumentAuditAnomalie(audit_id=audit_id, code="doublon", cible="doc", **commun))
        try:
            db.flush()
        except (IntegrityError, DBAPIError):
            db.rollback()
            print("  OK    la base refuse deux anomalies identiques sur le meme bloc")
        else:
            raise AssertionError("la base a accepte deux anomalies identiques sur le meme bloc")
    finally:
        db.rollback()
        if audit_id is not None:
            db.query(DocumentAuditAnomalie).filter(DocumentAuditAnomalie.audit_id == audit_id).delete()
            db.query(DocumentAudit).filter(DocumentAudit.id == audit_id).delete()
            db.commit()
        db.close()


def test_obligations_documentaire_unicite_et_type_borne():
    """3 colonnes (spec, option B) : unicite sur (document_type, obligation) et
    document_type borne a `statuts` -- un pacte n'a pas de checklist legale."""
    db = SessionLocal()
    crees = []
    try:
        base = dict(
            document_type="statuts",
            base_legale="C. com. L227-9",
            obligation="__test_persistance__ obligation",
        )
        ligne = ObligationDocumentaire(**base)
        db.add(ligne)
        crees.append(ligne)
        db.commit()
        assert ligne.id

        # l'unicite porte sur (document_type, obligation)
        doublon = ObligationDocumentaire(**base)
        db.add(doublon)
        try:
            db.flush()
        except (IntegrityError, DBAPIError):
            db.rollback()
            print("  OK    la base refuse deux obligations identiques")
        else:
            raise AssertionError("la base a accepte deux obligations identiques")

        # et le type de document est borne
        invalide = ObligationDocumentaire(
            document_type="contrat_de_travail",
            obligation="x", base_legale="x",
        )
        db.add(invalide)
        try:
            db.flush()
        except (IntegrityError, DBAPIError):
            db.rollback()
            print("  OK    la base refuse un document_type hors perimetre")
        else:
            raise AssertionError("la base a accepte un document_type hors perimetre")
    finally:
        db.rollback()
        if crees:
            db.query(ObligationDocumentaire).filter(
                ObligationDocumentaire.id.in_([o.id for o in crees if o.id])
            ).delete(synchronize_session=False)
            db.commit()
        db.close()


def test_cache_jugements_audit_aller_retour_et_upsert():
    """Le cache des jugements LLM : lecture/écriture, et réécrire la même clé
    (deux audits simultanés de la même version) met à jour sans planter."""
    from backend.entrepreneur.models.cache_jugement_audit import CacheJugementAudit
    from backend.entrepreneur.services.document_audit_cache_service import CacheJugementsDB

    cle = "f" * 63 + "e"  # 64 caractères, jamais une vraie clé
    db = SessionLocal()
    try:
        cache = CacheJugementsDB(db)
        assert cache.get(cle) is None
        cache.set(cle, '{"obligations": []}')
        assert cache.get(cle) == '{"obligations": []}'
        cache.set(cle, '{"obligations": [1]}')
        assert cache.get(cle) == '{"obligations": [1]}'
        assert db.query(CacheJugementAudit).filter(CacheJugementAudit.cle == cle).count() == 1
    finally:
        db.rollback()
        db.query(CacheJugementAudit).filter(CacheJugementAudit.cle == cle).delete(
            synchronize_session=False
        )
        db.commit()
        db.close()


if __name__ == "__main__":
    echecs = 0
    for nom, fonction in sorted(globals().items()):
        if not nom.startswith("test_") or not callable(fonction):
            continue
        try:
            fonction()
            print(f"  OK    {nom}")
        except Exception as exc:  # noqa: BLE001
            echecs += 1
            print(f"  ECHEC {nom}\n          {type(exc).__name__}: {exc}")
    print()
    print("  TOUT PASSE" if not echecs else f"  {echecs} ECHEC(S)")
    raise SystemExit(1 if echecs else 0)
