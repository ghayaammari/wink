"""Export PDF du rapport (spec 5.4) — aucune base, aucun réseau.

Lancer : python agents/document_audit_agent/tests/test_export_pdf_audit.py

Le PDF consomme le même `AuditRead` que l'écran. On le relit avec pypdf et on vérifie ce qui doit
survivre à l'impression : structure par famille, périmètre, « ce que le rapport ne couvre pas »,
source/confiance, anomalie signalée, aucun verdict, et la robustesse (caractères hors cp1252,
rapport vide, `&` et `<` dans le texte, rapport en cours refusé).
"""
from __future__ import annotations

import io
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from pypdf import PdfReader  # noqa: E402

from backend.entrepreneur.schemas.document_audit_schemas import (  # noqa: E402
    AnomalieRead, AuditRead, PerimetreRead, PreuveRead,
)
from backend.entrepreneur.services import document_audit_pdf_service as svc  # noqa: E402


def anomalie(**kw) -> AnomalieRead:
    base = dict(
        id=uuid4(), code="capital_divergent", code_controle="C-03", famille="OBS", gravite="bloquant",
        message_court="Capital différent", message="Le capital imprimé diffère de celui du projet.",
        cible_type="article", cible="art_capital", cible_libelle="Article 6 - Capital", est_ouvrable=True,
        cibles_additionnelles=None, champ="capital", valeur_actuelle="10 000", valeur_vivante="20 000",
        qui_intervient=None, regle_resolution=None, base_legale=None, correction_proposee=None,
        reformulation_proposee=None, source="code", confiance="haute", incertitude=None, notes=None,
        explication=None, statut="ouvert", signalee_fausse_motif=None,
    )
    base.update(kw)
    return AnomalieRead(**base)


def perimetre(**kw) -> PerimetreRead:
    base = dict(code_controle="C-03", libelle="Capital social", statut="avec_anomalies", nb_anomalies=1,
                duree_ms=5, detail=None)
    base.update(kw)
    return PerimetreRead(**base)


def rapport(anomalies=None, perim=None, statut="termine", **kw) -> AuditRead:
    perim = perim if perim is not None else [perimetre()]
    base = dict(
        id=uuid4(), document_version_id=uuid4(), document_type="statuts", statut=statut,
        analyse_le=datetime(2026, 10, 5, 14, 30, tzinfo=timezone.utc), duree_ms=120, perimetre=perim,
        compteurs={}, message_statut=None, anomalies=anomalies or [],
        controles_non_effectues=[p for p in perim if p.statut == "non_effectue"],
    )
    base.update(kw)
    return AuditRead(**base)


def texte(pdf: bytes) -> str:
    assert pdf.startswith(b"%PDF")
    return " ".join(" ".join((p.extract_text() or "").split()) for p in PdfReader(io.BytesIO(pdf)).pages)


def test_le_pdf_porte_l_entete_le_resume_et_le_perimetre():
    t = texte(svc.build_audit_report_pdf(rapport([anomalie()], compteurs={"bloquant": 1, "total": 1})))
    assert "Analyse de vos statuts" in t and "Analysé le 5 octobre 2026" in t
    assert "1 point à vérifier" in t and "Ce qui a été vérifié" in t and "Capital social" in t


def test_une_section_par_famille_dans_l_ordre_et_une_famille_vide_n_est_pas_imprimee():
    liste = [anomalie(famille="LEG", gravite="important", code="x"), anomalie(famille="INT", code="y"),
             anomalie(famille="OBS", code="z")]
    t = texte(svc.build_audit_report_pdf(rapport(liste)))
    assert t.index("Cohérence du document") < t.index("Écarts avec votre projet") < t.index("Obligations légales")
    t2 = texte(svc.build_audit_report_pdf(rapport([anomalie(famille="OBS")])))
    assert "Cohérence du document —" not in t2 and "Obligations légales —" not in t2


def test_pourquoi_que_faire_piste_et_valeurs_sont_imprimes():
    a = anomalie(
        famille="INT", valeur_actuelle="10 000", valeur_vivante="20 000",
        explication="Le capital doit être le même partout.", base_legale="Art. 1835 Code civil",
        regle_resolution="Le texte le plus récent prévaut.", correction_proposee="Aligner le capital.",
        que_faire="Relisez ensemble les passages.", pourquoi_demande="La loi demande de prévoir cette mention (X).",
    )
    t = texte(svc.build_audit_report_pdf(rapport([a])))
    for attendu in ("Dans le document : 10 000", "Dans votre projet : 20 000", "Pourquoi c'est demandé",
                    "Que faire : Relisez", "Pourquoi c'est un problème", "Piste de correction",
                    "Aligner le capital", "Simple suggestion"):
        assert attendu in t, attendu


def test_les_passages_en_conflit_sont_imprimes_avec_leur_citation_sans_code_technique():
    a = anomalie(
        famille="INT", code_controle="C-11", valeur_actuelle=None, valeur_vivante=None,
        preuves=[PreuveRead(libelle="Article 6", cible="a6", cible_type="article", est_ouvrable=True, citation="« 3 actions »"),
                 PreuveRead(libelle="Article 7", cible="a7", cible_type="article", est_ouvrable=True, citation="« 4 actions »")],
        notes_restantes=["Une note orpheline"],
    )
    t = texte(svc.build_audit_report_pdf(rapport([a])))
    assert "Article 6 « 3 actions »" in t and "Article 7 « 4 actions »" in t and "Une note orpheline" in t
    assert "C-11" not in t and "C-03" not in t


def test_un_tableau_d_ecarts_pour_l_obs_avec_les_deux_valeurs():
    a = anomalie(que_faire="Vérifiez lequel est juste.")
    t = texte(svc.build_audit_report_pdf(rapport([a])))
    assert "Information Dans le document Dans votre projet" in t
    assert t.count("Que faire : Vérifiez lequel est juste.") == 1


def test_fiabilite_toujours_imprimee_en_mots_simples():
    t = texte(svc.build_audit_report_pdf(rapport([anomalie(source="llm", confiance="faible", a_confirmer="x")])))
    assert "À confirmer par vous" in t and "fiabilité faible" in t
    t = texte(svc.build_audit_report_pdf(rapport([anomalie(source="code", confiance="haute")])))
    assert "Vérifié automatiquement par comparaison (fiabilité élevée)" in t


def test_une_anomalie_signalee_reste_imprimee_et_marquee():
    a = anomalie(statut="signalee_fausse", signalee_fausse_motif="Le capital est bon")
    t = texte(svc.build_audit_report_pdf(rapport([a])))
    assert "Capital différent" in t and "Signalée comme n'étant pas une erreur" in t and "Le capital est bon" in t


def test_les_limites_sont_imprimees_en_mots_simples_sans_le_detail_technique():
    p = [perimetre(statut="sans_anomalie", nb_anomalies=0, detail="instantané figé", limite="Les renvois ne sont pas contrôlés.")]
    t = texte(svc.build_audit_report_pdf(rapport([anomalie()], perim=p, statut="partiel", message_statut="Un contrôle n'a pas tourné.")))
    assert "Les limites de cette analyse" in t and "Les renvois ne sont pas contrôlés." in t
    assert "Un contrôle n'a pas tourné." in t
    # une limite de couverture seule ne dit pas « partielle » : l'analyse est terminée
    assert "L'analyse est terminée" in t and "L'analyse est partielle" not in t
    assert "instantané figé" not in t


def test_partielle_seulement_si_une_verification_n_a_pas_pu_etre_faite():
    p = [perimetre(statut="non_effectue", nb_anomalies=0, limite="Ce contrôle n'a pas tourné.")]
    t = texte(svc.build_audit_report_pdf(rapport([anomalie()], perim=p, statut="partiel")))
    assert "L'analyse est partielle" in t and "n'a pas pu être faite" in t


def test_sans_anomalie_le_pdf_ne_dit_jamais_conforme():
    t = texte(svc.build_audit_report_pdf(rapport([], perim=[perimetre(statut="sans_anomalie", nb_anomalies=0)])))
    assert "Aucun point signalé" in t and "ne veut pas dire que le document est conforme" in t
    assert "rien trouvé" in t


def test_sans_anomalie_mais_controle_non_effectue_le_dit():
    p = [perimetre(statut="non_effectue", nb_anomalies=0)]
    t = texte(svc.build_audit_report_pdf(rapport([], perim=p, statut="partiel")))
    assert "1 vérification(s) n'ont pas pu être faites" in t


def test_aucun_verdict_dans_le_pdf():
    t = texte(svc.build_audit_report_pdf(rapport([anomalie()], compteurs={"bloquant": 1}))).lower()
    for interdit in ("document conforme", "score", "aucun risque"):
        assert interdit not in t.replace("ne veut pas dire que le document est conforme", ""), interdit


def test_caracteres_speciaux_et_hors_cp1252_ne_cassent_pas_le_rendu():
    a = anomalie(famille="INT", message="Dupont & Associés <SAS> → capital ≠ 10 000 €", valeur_actuelle="a < b & c")
    t = texte(svc.build_audit_report_pdf(rapport([a])))
    assert "Dupont & Associés <SAS>" in t and "€" in t and "?" in t


def test_un_rapport_en_cours_est_refuse():
    try:
        svc.build_audit_report_pdf(rapport([], statut="en_cours"))
    except ValueError:
        return
    raise AssertionError("un rapport en cours ne doit pas être exporté")


def test_beaucoup_d_anomalies_font_plusieurs_pages_sans_erreur():
    liste = [anomalie(code=f"c{i}", cible=f"s{i}", cible_libelle=f"Article {i}", message="x " * 80) for i in range(80)]
    pdf = svc.build_audit_report_pdf(rapport(liste))
    assert len(PdfReader(io.BytesIO(pdf)).pages) > 3


def test_des_anomalies_sans_cible_sont_rangees_sous_ensemble_du_document():
    liste = [anomalie(code=f"c{k}", cible=None, cible_libelle=None, cible_type="document", famille="LEG") for k in (1, 2)]
    t = texte(svc.build_audit_report_pdf(rapport(liste)))
    assert "Ensemble du document · 2 points" in t and "(sans cible)" not in t


def test_une_anomalie_seule_n_a_pas_d_en_tete_d_endroit():
    a = anomalie(cible=None, cible_libelle=None, cible_type="document", famille="LEG")
    t = texte(svc.build_audit_report_pdf(rapport([a])))
    assert "Ensemble du document" not in t and "(sans cible)" not in t


def test_l_ordre_de_gravite_est_respecte_dans_un_groupe():
    liste = [anomalie(code="a", gravite="mineur", message_court="Petit souci"),
             anomalie(code="b", gravite="bloquant", message_court="Gros souci")]
    t = texte(svc.build_audit_report_pdf(rapport(liste)))
    assert t.index("Gros souci") < t.index("Petit souci")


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


def test_le_nom_du_fichier_est_imprime_sous_le_titre():
    t = texte(svc.build_audit_report_pdf(rapport([anomalie()], document_nom="statuts-sas_ma-societe.pdf")))
    assert "Document : statuts-sas_ma-societe.pdf" in t
    assert t.index("Document : statuts-sas_ma-societe.pdf") < t.index("Analysé le")


def test_sans_nom_de_fichier_aucune_ligne_vide_n_est_imprimee():
    t = texte(svc.build_audit_report_pdf(rapport([anomalie()])))
    assert "Document :" not in t
