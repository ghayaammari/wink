"""Contrat API de l'audit : chaque champ de `AnomalieRead` est renseigné par le routeur.

Lancer : python agents/document_audit_agent/tests/test_contrat_api_audit.py

Le routeur construit `AnomalieRead(...)` champ par champ, à la main. Un champ ajouté au schéma
mais oublié là-bas n'a aucune erreur : il vaut silencieusement son défaut (`None`), et l'écran
n'affiche rien. C'est arrivé avec `explication` ; ce test échoue à la place de l'utilisateur.

(Test de texte du routeur, sans base : le montage complet demande une session SQLAlchemy.
L'architecture du projet ne prévoit pas de dossier de tests côté backend, ils vivent donc ici.)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from backend.entrepreneur.schemas.document_audit_schemas import AnomalieRead  # noqa: E402

ROUTEUR = RACINE / "backend" / "entrepreneur" / "routes" / "document_audit_router.py"


def _bloc_anomalie_read() -> str:
    source = ROUTEUR.read_text(encoding="utf-8")
    # La construction vit dans `_anomalie_read`, partagée par le rapport et par le signalement.
    debut = source.index("return AnomalieRead(", source.index("def _anomalie_read"))
    fin = source.index("\n\n\n", debut)
    return source[debut:fin]


def test_le_routeur_renseigne_chaque_champ_de_anomalie_read():
    bloc = _bloc_anomalie_read()
    oublies = [
        nom for nom in AnomalieRead.model_fields
        if not re.search(rf"\b{re.escape(nom)}\s*=", bloc)
    ]
    assert not oublies, f"champs de AnomalieRead jamais renseignés par le routeur : {oublies}"


def test_les_champs_de_la_zone_pourquoi_sont_exposes():
    for nom in ("base_legale", "correction_proposee", "reformulation_proposee",
                "regle_resolution", "explication", "valeur_vivante", "cibles_additionnelles", "famille"):
        assert nom in AnomalieRead.model_fields, nom


def test_les_champs_nouveaux_ont_un_defaut_pour_les_anciennes_lignes():
    for nom in ("base_legale", "correction_proposee", "reformulation_proposee", "explication"):
        assert not AnomalieRead.model_fields[nom].is_required(), nom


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


def test_une_analyse_se_designe_par_son_identifiant_pas_par_la_version_du_document():
    """Une version de document peut avoir plusieurs analyses (1-P.3) : lire « par version » renverrait
    toujours la plus récente, et l'ancienne ne s'afficherait jamais (ni ne s'exporterait en PDF)."""
    source = ROUTEUR.read_text(encoding="utf-8")
    service = (RACINE / "backend" / "entrepreneur" / "services" / "document_audit_service.py").read_text(encoding="utf-8")
    assert "audit/reports/{audit_id}" in source and "audit/reports/{audit_id}/pdf" in source
    assert "lire_audit_par_version" not in source and "lire_audit_par_version" not in service
    assert "{version_id}" not in source
    # Le projet ET le document sont filtrés dans la requête : l'identifiant d'un autre document n'existe pas.
    corps = service[service.index("def lire_audit_par_id"):service.index("def lister_audits")]
    assert "Document.project_id == project.id" in corps and "Document.id == document_id" in corps


def test_la_progression_est_exposee_par_le_rapport_et_par_la_liste():
    """Le routeur construit `AuditRead` / `AuditHistoriqueRead` à la main : un champ de progression
    oublié vaudrait son défaut, et l'écran n'afficherait aucun avancement sans erreur."""
    source = ROUTEUR.read_text(encoding="utf-8")
    bloc = source[source.index("def _audit_read"):source.index("# ----", source.index("def _audit_read"))]
    for champ in ("etapes=", "progression=", "en_pause_jusqua=", "message_pause="):
        assert champ in bloc, f"AuditRead : `{champ}` n'est pas renseigné"
    historique = source[source.index("AuditHistoriqueRead("):source.index("for r in rapports")]
    assert "progression=" in historique


def test_le_coffre_fort_lit_les_dernieres_analyses_en_une_requete():
    """Une route pour tout le projet, une requête `DISTINCT ON` : lire l'historique document par
    document depuis le navigateur serait un N+1."""
    source = ROUTEUR.read_text(encoding="utf-8")
    service = (RACINE / "backend" / "entrepreneur" / "services" / "document_audit_service.py").read_text(encoding="utf-8")
    assert '"/{project_id}/audit/latest"' in source
    corps = service[service.index("def derniers_audits_du_projet"):service.index("def _dernier_rapport")]
    assert ".distinct(Document.id)" in corps
    assert "get_owned_project" in corps, "le projet doit appartenir à l'utilisateur"
    assert "Document.project_id == project.id" in corps


def test_un_document_jamais_analyse_n_a_pas_de_progression_inventee():
    from backend.entrepreneur.schemas.document_audit_schemas import AuditDernierRead, ProgressionRead

    assert ProgressionRead().total == 0
    dernier = AuditDernierRead(
        document_id="00000000-0000-0000-0000-000000000001",
        audit_id="00000000-0000-0000-0000-000000000002",
        statut="termine",
        analyse_le="2026-10-06T00:00:00+00:00",
    )
    assert dernier.nb_points == 0 and dernier.progression.total == 0
