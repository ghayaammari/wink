"""Journal interne de complétude structurelle : un log, jamais une anomalie.

Lancer : python agents/document_audit_agent/tests/test_journal_completude_structurelle.py
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from agents.document_audit_agent import document_audit_agent as agent  # noqa: E402
from agents.document_audit_agent.contexte_audit import (  # noqa: E402
    BlocAudite, ContexteAudit, SectionGabarit,
)
from agents.document_audit_agent.tools import journal_completude_structurelle as journal  # noqa: E402


def section(code, obligatoire=True):
    return SectionGabarit(code_section=code, comportement="texte_statique",
                          obligatoire=obligatoire, titre=code, article=None)


def contexte(gabarit, presentes):
    bloc = BlocAudite(ordre=1, libelle="a", type_bloc="article", titre="A", texte="t",
                      page_debut=1, code_section="s1", code_clause=None,
                      article_reference=None, numero_affiche=None)
    return ContexteAudit(document_version_id="v1", document_type="statuts", version_number=1,
                         instance=SimpleNamespace(blocs=[]), blocs=[bloc],
                         gabarit={s.code_section: s for s in gabarit},
                         sections_presentes=set(presentes))


class Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lignes = []

    def emit(self, record):
        self.lignes.append((record.levelno, record.getMessage()))


def avec_capture(fonction):
    h = Capture()
    log = logging.getLogger(journal.__name__)
    log.addHandler(h)
    log.setLevel(logging.INFO)
    try:
        resultat = fonction()
    finally:
        log.removeHandler(h)
    return resultat, h.lignes


def test_le_constat_compte_attendues_presentes_et_absentes():
    ctx = contexte([section("a"), section("b"), section("c"), section("d", obligatoire=False)],
                   presentes=["a", "d"])
    c = journal.constater(ctx)
    assert (c.attendues, c.presentes, c.absentes) == (3, 1, ["b", "c"])


def test_le_journal_ecrit_un_log_info_qui_ne_parle_pas_de_defaut():
    ctx = contexte([section("a"), section("b")], presentes=["a"])
    _, lignes = avec_capture(lambda: journal.journaliser(ctx))
    assert len(lignes) == 1 and lignes[0][0] == logging.INFO
    assert "1 absente(s)" in lignes[0][1] and "b" in lignes[0][1]
    assert "pas un defaut" in lignes[0][1]


def test_un_gabarit_vide_n_est_pas_journalise_comme_complet():
    ctx = contexte([], presentes=[])
    resultat, lignes = avec_capture(lambda: journal.journaliser(ctx))
    assert resultat is None
    assert "indisponible" in lignes[0][1] and "0 absente" not in lignes[0][1]


def test_le_journal_ne_leve_jamais():
    ctx = contexte([section("a")], presentes=[])
    ctx.gabarit = None  # contexte cassé
    assert journal.journaliser(ctx) is None


def test_la_liste_loguee_est_plafonnee_mais_le_total_reste_exact():
    n = journal.MAX_CODES_LOGUES + 5
    ctx = contexte([section(f"s{i:03d}") for i in range(n)], presentes=[])
    _, lignes = avec_capture(lambda: journal.journaliser(ctx))
    assert f"{n} absente(s)" in lignes[0][1] and lignes[0][1].rstrip().endswith("...")


def test_l_audit_n_expose_rien_du_journal_dans_le_rapport():
    ctx = contexte([section("a"), section("b")], presentes=["a"])
    rapport = agent.auditer(ctx, finaliser=True)
    assert all("structurel" not in (p.libelle + (p.detail or "")).lower() for p in rapport.perimetre)
    assert all("structurel" not in (a.code or "").lower() for a in rapport.anomalies)
    assert journal_absent_des_controles()


def journal_absent_des_controles():
    toutes = [c for liste in agent.CONTROLES_PAR_DOCUMENT.values() for c in liste]
    toutes += [c for liste in agent.CONTROLES_LLM_PAR_DOCUMENT.values() for c in liste]
    return journal not in toutes


def test_l_audit_declenche_le_journal_une_fois():
    ctx = contexte([section("a"), section("b")], presentes=["a"])
    _, lignes = avec_capture(lambda: agent.auditer(ctx, finaliser=True))
    assert sum("Completude structurelle" in m for _, m in lignes) == 1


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
