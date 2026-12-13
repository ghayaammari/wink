"""Spec 1-P.2 : un bloc introuvable dans le PDF n'est jamais « vérifié par défaut ».

Lancer : python agents/document_audit_agent/tests/test_blocs_non_localises.py

Garanties testées (au niveau de l'orchestrateur, une seule fois pour tous les contrôles) :
- aucun bloc non localisé -> périmètre inchangé, rapport `termine` ;
- bloc non localisé -> chaque contrôle effectué le dit (`blocs_non_verifies`),
  le rapport est `partiel`, et le tout reste cohérent (`incoherences() == []`) ;
- un contrôle `non_effectue` ne porte pas de blocs non vérifiés (il n'a rien vérifié du tout) ;
- un bloc sans attribut `trouve_dans_pdf` (ancien format) est considéré localisé.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from agents.document_audit_agent import document_audit_agent as agent  # noqa: E402
from agents.document_audit_agent.contexte_audit import BlocAudite, ContexteAudit  # noqa: E402

OBLIGATIONS = [{"obligation": "La dénomination sociale", "base_legale": "C. com. L210-2"}]


def bloc_audite():
    return BlocAudite(ordre=1, libelle="a", type_bloc="article", titre="Article 1",
                      texte="La société est dénommée Wink.", page_debut=1, code_section="s1",
                      code_clause=None, article_reference=None, numero_affiche=None)


def bloc_instance(libelle, trouve=True, avec_attribut=True):
    attrs = {"libelle": libelle, "titre": libelle, "ordre": 1}
    if avec_attribut:
        attrs["trouve_dans_pdf"] = trouve
    return SimpleNamespace(**attrs)


def contexte(blocs_instance, document_type="statuts"):
    return ContexteAudit(document_version_id="v1", document_type=document_type, version_number=1,
                         instance=SimpleNamespace(blocs=blocs_instance), blocs=[bloc_audite()],
                         obligations=OBLIGATIONS)


def faux_llm(systeme, utilisateur):
    donnees = json.loads(utilisateur)
    if "articles" in donnees:
        return json.dumps({"obligations": [{"id": 0, "couverte": True, "code_section": "s1",
                                             "citation": "La société est dénommée Wink."}]})
    return json.dumps({"jugements": []})


def test_aucun_bloc_non_localise_ne_change_rien():
    rapport = agent.auditer(contexte([bloc_instance("Art. 1"), bloc_instance("Art. 2")]),
                            finaliser=True)
    assert agent.blocs_non_localises(contexte([bloc_instance("Art. 1")])) == []
    assert all(p.blocs_non_verifies == [] for p in rapport.perimetre)
    assert rapport.statut == "termine", rapport.statut
    assert rapport.incoherences() == []


def test_un_bloc_non_localise_marque_chaque_controle_effectue_et_rend_le_rapport_partiel():
    ctx = contexte([bloc_instance("Art. 1"), bloc_instance("Art. 7", trouve=False)])
    assert agent.blocs_non_localises(ctx) == ["Art. 7"]
    rapport = agent.auditer(ctx, finaliser=True)
    effectues = [p for p in rapport.perimetre if p.statut != "non_effectue"]
    assert effectues, "il faut au moins un controle effectue pour ce test"
    for p in effectues:
        assert p.blocs_non_verifies == ["Art. 7"], p.code_controle
        assert p.detail and "Art. 7" in p.detail, p.code_controle
    assert rapport.statut == "partiel", rapport.statut
    assert rapport.incoherences() == [], rapport.incoherences()


def test_les_controles_tournent_quand_meme_sur_le_reste_du_document():
    ctx = contexte([bloc_instance("Art. 7", trouve=False)])
    rapport = agent.auditer(ctx, finaliser=True)
    assert any(p.statut != "non_effectue" for p in rapport.perimetre)


def test_un_bloc_sans_attribut_trouve_dans_pdf_est_considere_localise():
    ctx = contexte([bloc_instance("Art. 1", avec_attribut=False)])
    assert agent.blocs_non_localises(ctx) == []


def test_un_libelle_manquant_retombe_sur_le_titre_puis_sur_le_numero():
    sans_libelle = SimpleNamespace(libelle=None, titre="Titre X", ordre=3, trouve_dans_pdf=False)
    sans_rien = SimpleNamespace(libelle=None, titre=None, ordre=4, trouve_dans_pdf=False)
    ctx = contexte([sans_libelle, sans_rien])
    assert agent.blocs_non_localises(ctx) == ["Titre X", "bloc 4"]


def test_second_temps_marque_les_controles_effectues_mais_pas_les_non_effectues():
    ctx = contexte([bloc_instance("Art. 7", trouve=False)])
    rapport = agent.auditer(ctx, finaliser=False)
    ctx.appel_llm = faux_llm
    agent.auditer_llm(ctx, rapport)
    c01 = next(p for p in rapport.perimetre if p.code_controle == "C-01")
    assert c01.statut != "non_effectue" and c01.blocs_non_verifies == ["Art. 7"]
    assert rapport.statut == "partiel" and rapport.incoherences() == []

    ctx2 = contexte([bloc_instance("Art. 7", trouve=False)])
    rapport2 = agent.auditer(ctx2, finaliser=False)
    ctx2.appel_llm = None  # pas de client LLM -> C-01 non effectue
    agent.auditer_llm(ctx2, rapport2)
    c01b = next(p for p in rapport2.perimetre if p.code_controle == "C-01")
    assert c01b.statut == "non_effectue" and c01b.blocs_non_verifies == []


def test_to_dict_expose_blocs_non_verifies():
    ctx = contexte([bloc_instance("Art. 7", trouve=False)])
    d = agent.auditer(ctx, finaliser=True).to_dict()
    assert all("blocs_non_verifies" in p for p in d["perimetre"])
    assert any(p["blocs_non_verifies"] == ["Art. 7"] for p in d["perimetre"])


def test_la_liste_citee_est_plafonnee():
    blocs = [bloc_instance(f"Art. {i}", trouve=False) for i in range(agent.MAX_BLOCS_CITES + 4)]
    detail = agent._detail_avec_blocs("base", agent.blocs_non_localises(contexte(blocs)))
    assert detail.startswith("base") and f"{len(blocs)} partie" in detail
    assert f"Art. {agent.MAX_BLOCS_CITES + 3}" not in detail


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
