"""Chargement des règles de conflit dans le contexte d'audit — service 1.1.17, C-11.

La lecture réelle de la table se vérifie contre la base ; ici, une fausse session
suffit pour tester ce qui est de notre responsabilité : l'ordre fixe et la forme.
"""
import os
from types import SimpleNamespace

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost/x")

from backend.entrepreneur.services.document_audit_context_service import charger_regles_conflict  # noqa: E402
from backend.shared.knowledge_base.models.regle_conflict import CODES_REGLE_CONFLICT  # noqa: E402


class FausseSession:
    def __init__(self, lignes):
        self._lignes = lignes

    def query(self, _modele):
        return self

    def all(self):
        return list(self._lignes)


def _ligne(code, base=None):
    return SimpleNamespace(code_regle=code, description_regle=f"desc {code}", exemple=f"ex {code}", base_legale=base)


def test_ordre_fixe_quel_que_soit_l_ordre_de_lecture():
    melangees = [_ligne(c) for c in reversed(CODES_REGLE_CONFLICT)]
    assert [r["code_regle"] for r in charger_regles_conflict(FausseSession(melangees))] == list(CODES_REGLE_CONFLICT)


def test_code_inconnu_passe_en_dernier_sans_perdre_les_autres():
    lignes = [_ligne("zzz_ajoutee_a_la_main"), _ligne("silence"), _ligne("specifique")]
    codes = [r["code_regle"] for r in charger_regles_conflict(FausseSession(lignes))]
    assert codes == ["specifique", "silence", "zzz_ajoutee_a_la_main"]


def test_forme_des_dictionnaires_et_base_legale_nulle():
    (regle,) = charger_regles_conflict(FausseSession([_ligne("specifique")]))
    assert set(regle) == {"code_regle", "description_regle", "exemple", "base_legale"}
    assert regle["base_legale"] is None


def test_table_vide_donne_une_liste_vide():
    assert charger_regles_conflict(FausseSession([])) == []


def _contexte(**kw):
    from agents.document_audit_agent.contexte_audit import ContexteAudit

    instance = SimpleNamespace(couverture=lambda: {})
    return ContexteAudit(
        document_version_id="v1", document_type="statuts", version_number=1, instance=instance, **kw
    )


def test_le_contexte_porte_les_regles_et_les_compte():
    ctx = _contexte(regles_conflict=[{"code_regle": "silence"}, {"code_regle": "specifique"}])
    assert ctx.couverture()["regles_conflict"] == 2
    assert "2 règle(s) de conflit" in ctx.resume()


def test_le_contexte_sans_regles_le_dit_par_un_zero():
    ctx = _contexte()
    assert ctx.regles_conflict == []
    assert ctx.couverture()["regles_conflict"] == 0
