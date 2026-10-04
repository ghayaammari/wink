"""Orchestrateur de chunking + embedding — périmètre CONFORMITÉ (EPIC-03).

Enchaîne les chunkers qui alimentent les agents de conformité et
l'agent réglementaire, avec le même préliminaire bloquant, la même isolation
par chunker et les mêmes compteurs que `collect_compliance.py`.

Lancement :
    python -m backend.shared.knowledge_base.scripts.chunk_and_embed_compliance
    python -m backend.shared.knowledge_base.scripts.chunk_and_embed_compliance --executer

Dry-run par défaut.

LES 2 CHUNKERS DU PÉRIMÈTRE CONFORMITÉ
---------------------------------------
1. `chunk_and_embed_legal_texts`     -> alimente compliance_agent_rgpd,
                                         compliance_agent_ai_act,
                                         compliance_agent_healthtech_gap,
                                         compliance_agent_fintech_gap,
                                         compliance_agent_secnumcloud
2. `chunk_and_embed_administrative_guides` -> alimente administrative_agent
                                         (l'agent réglementaire)

Les 2 autres chunkers du dépôt (`chunk_and_embed_sector_insurance`,
`chunk_and_embed_legal_announcement_guides`) sont HORS périmètre conformité :
ils sont listes dans CHUNKERS mais désactivés (`actif=False`). Les activer
= passer `actif=True`, rien d'autre.

LE PIÈGE PRINCIPAL, DIT ET AFFICHÉ PAR CE SCRIPT
------------------------------------------------
Les deux chunkers ne traitent QUE les lignes `statut_contenu = 'valide_humain'`.
Tout ce que la collecte laisse en `extrait_automatique` est donc IGNORÉ
silencieusement par le script lui-même. Conséquence : collecter 300 articles
puis lancer ce script sans valider donne « 0 chunk » sans la moindre erreur
visible — et les agents restent muets en pensant que le corpus est vide.

Ce script affiche donc explicitement le nombre de lignes en attente AVANT de
lancer quoi que ce soit, et signale clairement le cas « 0 chunk produit ».

Aucune relecture du code de chunking : ces scripts sont déjà idempotents
(upsert sur `(source_type, source_id, chunk_index)` + saut des chunks dont le
texte ET le modèle sont inchangés). Ce fichier ne fait que les appeler.
"""
from __future__ import annotations

import argparse
import importlib
import sys
import time
from dataclasses import dataclass, field

from sqlalchemy import text

from backend.shared.database import engine
from backend.shared.knowledge_base.scripts import _corpus_utils as corpus_utils


@dataclass(frozen=True)
class Chunker:
    nom: str
    module: str
    table_lecture: str
    source_type_ecrit: str
    domaines: tuple[str, ...]
    actif: bool = True
    hors_perimetre: str = ""


CHUNKERS: tuple[Chunker, ...] = (
    Chunker(
        nom="chunk_and_embed_legal_texts",
        module="backend.shared.knowledge_base.scripts.chunk_and_embed_legal_texts",
        table_lecture="legal_texts",
        source_type_ecrit="legal_texts",
        domaines=(
            "rgpd",
            "ai_act",
            "secteur_fintech",
            "secteur_healthtech",
            "certification_secnumcloud",
            "pacte_fondateurs",
            "forme_juridique",
            "statuts_societe",
            "annonce_legale",
        ),
    ),
    Chunker(
        nom="chunk_and_embed_administrative_guides",
        module="backend.shared.knowledge_base.scripts.chunk_and_embed_administrative_guides",
        table_lecture="administrative_guides",
        source_type_ecrit="administrative_guides",
        domaines=("pacte_fondateurs", "pre_depot", "statuts", "tarifs", "annonce_legale"),
    ),
    Chunker(
        nom="chunk_and_embed_sector_insurance",
        module="backend.shared.knowledge_base.scripts.chunk_and_embed_sector_insurance",
        table_lecture="sector_insurance_recommendations",
        source_type_ecrit="sector_insurance_recommendations",
        domaines=("assurance_sectorielle",),
        actif=False,
        hors_perimetre="volet assurance (service 1.1.10), pas de la conformite EPIC-03",
    ),
    Chunker(
        nom="chunk_and_embed_legal_announcement_guides",
        module="backend.shared.knowledge_base.scripts.chunk_and_embed_legal_announcement_guides",
        table_lecture="legal_announcement_guides",
        source_type_ecrit="legal_announcement_guides",
        domaines=("annonce_legale",),
        actif=False,
        hors_perimetre="guides d'annonce legale, pas de la conformite EPIC-03",
    ),
)

DOMAINES_CONFORMITE = (
    "rgpd",
    "ai_act",
    "secteur_fintech",
    "secteur_healthtech",
    "certification_secnumcloud",
)


# ---------------------------------------------------------------------------


def _compter(table: str) -> int:
    with engine.connect() as conn:
        return conn.execute(text(f"select count(*) from {table}")).scalar()


def _statuts(table: str) -> dict[str, int]:
    with engine.connect() as conn:
        return {
            r[0]: r[1]
            for r in conn.execute(text(f"select statut_contenu, count(*) from {table} group by 1"))
        }


def _chunks(source_type: str, domaine: str | None = None) -> int:
    with engine.connect() as conn:
        sql = "select count(*) from content_embeddings where source_type = :s"
        params: dict[str, object] = {"s": source_type}
        if domaine:
            sql += " and domaine = :d"
            params["d"] = domaine
        return conn.execute(text(sql), params).scalar()


def _verifier_prerequis(chunkers: list[Chunker]) -> list[str]:
    problemes: list[str] = []
    autorises = corpus_utils.domaines_autorises()
    if not autorises:
        problemes.append(
            "ck_content_embeddings_domaine introuvable ou illisible : verifie la "
            "migration 6f1a2c9d3e5b"
        )
    else:
        manquants = [d for d in DOMAINES_CONFORMITE if d not in autorises]
        if manquants:
            problemes.append(
                f"ck_content_embeddings_domaine refuse {manquants} : l'insertion des "
                f"chunks echouerait sur un CheckViolation. Applique : "
                f"alembic upgrade d4e5f6a7b8c9"
            )
    if "type_source" not in corpus_utils.colonnes("legal_texts"):
        problemes.append(
            "legal_texts.type_source ABSENT : la lecture des articles a chunker "
            "echouera sur UndefinedColumn. Applique : alembic upgrade d4e5f6a7b8c9"
        )
    return problemes


@dataclass
class Resultat:
    nom: str
    statut: str
    detail: str
    duree: float
    chunks_avant: int = 0
    chunks_apres: int = 0
    domaines: tuple[str, ...] = field(default_factory=tuple)


def _afficher_plan(chunkers: list[Chunker]) -> None:
    print("=== PLAN DE CHUNKING (dry-run, rien n'est ecrit) ===\n")
    for i, c in enumerate(chunkers, 1):
        statuts = _statuts(c.table_lecture)
        a_traiter = statuts.get("valide_humain", 0)
        en_attente = statuts.get("extrait_automatique", 0)
        print(f"[{i}/{len(chunkers)}] {c.nom}")
        print(f"      table lue    : {c.table_lecture}")
        print(f"      source_type  : {c.source_type_ecrit}")
        print(f"      a chunker    : {a_traiter} ligne(s) 'valide_humain'")
        print(f"      EN ATTENTE   : {en_attente} ligne(s) 'extrait_automatique' "
              f"-> IGNOREES par le script")
        print(f"      chunks atuais: {_chunks(c.source_type_ecrit)}")
        print()
    print("Relance avec --executer pour chunker.")


def run(args: argparse.Namespace) -> int:
    chunkers = [c for c in CHUNKERS if c.actif]
    if args.ignorer:
        chunkers = [c for c in chunkers if c.nom not in set(args.ignorer)]
    if not chunkers:
        print("Aucun chunker selectionne.", file=sys.stderr)
        return 2

    if not args.executer:
        _afficher_plan(chunkers)
        return 0

    print("=== PRELIMINAIRE ===")
    problemes = _verifier_prerequis(chunkers)
    if problemes:
        print("\nPrealable manquant — aucun chunking lance :\n")
        for p in problemes:
            print(f"  - {p}")
        print("\nRien n'a ete ecrit.")
        return 1
    print("OK — colonnes et contraintes en place.\n")

    total_attente = 0
    for c in chunkers:
        total_attente += _statuts(c.table_lecture).get("extrait_automatique", 0)
    if total_attente and not args.forcer:
        print("=" * 78)
        print(f"ATTENTION — {total_attente} ligne(s) en 'extrait_automatique'")
        print("=" * 78)
        print(
            "Les chunkers ne traitent QUE les lignes 'valide_humain'. Ces lignes\n"
            "seront IGNOREES silencieusement. Deux options :\n"
            "  1. valider manuellement sur /admin/legal-texts et "
            "/admin/administrative-guides,\n"
            "     puis relancer ce script ;\n"
            "  2. relancer collect_compliance.py avec --valider-automatique "
            "--j-ai-lu\n"
            "     (contournement trace, a revertir apres la collecte).\n"
        )
        print("  --forcer  : chunker malgre tout les lignes en attente")
        print("  (elles resteront non chunkees, c'est le but du message ci-dessus)")
        print()
        if not args.forcer:
            print("Arret. Relance avec --executer --forcer pour passer outre.")
            return 1

    resultats: list[Resultat] = []
    for i, c in enumerate(chunkers, 1):
        print("-" * 78)
        print(f"[{i}/{len(chunkers)}] {c.nom}")
        avant = _chunks(c.source_type_ecrit)
        debut = time.monotonic()
        try:
            importlib.import_module(c.module).run()
            statut, detail = "OK", ""
        except Exception as exc:  # noqa: BLE001
            statut = "ERREUR"
            detail = f"{type(exc).__name__}: {exc}".replace("\n", " ")[:300]
        duree = time.monotonic() - debut
        apres = _chunks(c.source_type_ecrit)
        if statut == "OK" and apres == avant:
            statut = "IGNORE"
            detail = detail or "aucun nouveau chunk (tout etait deja a jour)"
        resultats.append(
            Resultat(c.nom, statut, detail, duree, avant, apres, c.domaines)
        )
        print(f"  -> {statut}  +{apres - avant} chunk(s)  ({duree:.1f}s)")
        if detail:
            print(f"     {detail}")
        sys.stdout.flush()

    print("\n" + "=" * 78)
    print("CHUNKS PAR DOMAINE DE CONFORMITE")
    print("=" * 78)
    print(f"  {'domaine':28}{'chunks':>10}   agent alimenté")
    agents = {
        "rgpd": "compliance_agent_rgpd",
        "ai_act": "compliance_agent_ai_act",
        "secteur_healthtech": "compliance_agent_healthtech_gap",
        "secteur_fintech": "compliance_agent_fintech_gap",
        "certification_secnumcloud": "compliance_agent_secnumcloud",
    }
    total_conf = 0
    for d in DOMAINES_CONFORMITE:
        n = _chunks("legal_texts", d)
        total_conf += n
        marque = "" if n else "   <-- VIDE, l'agent n'a rien a chercher"
        print(f"  {d:28}{n:>10}   {agents[d]}{marque}")
    for d in ("pacte_fondateurs", "pre_depot", "statuts", "tarifs", "annonce_legale"):
        n = _chunks("administrative_guides", d)
        if n:
            print(f"  {d:28}{n:>10}   administrative_agent (agent reglementaire)")

    print()
    n_ok = sum(1 for r in resultats if r.statut == "OK")
    n_err = sum(1 for r in resultats if r.statut == "ERREUR")
    print(f"{n_ok} OK, {len(resultats) - n_ok - n_err} ignore(s), {n_err} erreur(s)")

    if total_conf == 0:
        print(
            "\n0 chunk sur les 5 domaines de conformite : les 5 compliance_agent\n"
            "ont un corpus VIDE. Verifie avec verify_corpus.py ce qui bloque le\n"
            "pipeline (collecte ? validation ? chunking ?)."
        )

    print("\nVerifie avec : python -m backend.shared.knowledge_base.scripts.verify_corpus")
    return 1 if n_err else 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Chunking + embedding des donnees de conformite (EPIC-03).",
    )
    parser.add_argument("--executer", action="store_true", help="Chunke pour de vrai.")
    parser.add_argument("--ignorer", nargs="+", metavar="NOM", help="Saute ces chunkers.")
    parser.add_argument(
        "--forcer",
        action="store_true",
        help="Chunker malgre des lignes en 'extrait_automatique' (elles restent non chunkees).",
    )
    sys.exit(run(parser.parse_args()))


if __name__ == "__main__":
    main()
