"""Vérification du corpus documentaire — LECTURE SEULE, n'écrit rien.

Ne lance aucun autre script, ne modifie aucune ligne. Sert à dire, après une
collecte + un chunking, *ce qui* bloque et *où* : collecte pas faite ? ligne
jamais validée ? chunker pas lancé ? contrainte pas élargie ?

Lancement :
    python -m backend.shared.knowledge_base.scripts.verify_corpus
    python -m backend.shared.knowledge_base.scripts.verify_corpus --smoke-test

9 contrôles, chacun OK / WARN / KO, plus un DIAGNOSTIC qui distingue les
3 causes possibles d'un domaine à 0 chunk (c'est le contrôle le plus utile en
pratique : « 0 chunk » seul ne dit rien).

--smoke-test : 1 recherche vectorielle réelle par domaine de conformité
(1 appel Groq par domaine). C'est la seule preuve qu'un agent pourra
réellement répondre, pas seulement que des lignes existent.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import text

from backend.shared.database import engine
from backend.shared.knowledge_base.scripts import _corpus_utils as corpus_utils

_TRACE_AUTO_VALIDATION = (
    Path(__file__).parent / "data" / "auto_valide_humain.json"
)

DOMAINES_CONFORMITE = (
    "rgpd",
    "ai_act",
    "secteur_fintech",
    "secteur_healthtech",
    "certification_secnumcloud",
)
DOMAINES_ADMIN = ("pacte_fondateurs", "pre_depot", "statuts", "tarifs", "annonce_legale")

_TABLES = ("legal_texts", "administrative_guides", "content_embeddings")

OK, WARN, KO = "OK", "WARN", "KO"


@dataclass
class Resultat:
    numero: int
    titre: str
    statut: str
    details: list[str]


# ---------------------------------------------------------------------------
# Helpers de lecture
# ---------------------------------------------------------------------------


def _q(sql: str, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).fetchall()


def _compte(sql: str, **params) -> int:
    r = _q(sql, **params)
    return r[0][0] if r else 0


def _modele_embedding() -> str:
    from agents.config.loader import get_llm_config

    return get_llm_config()["embedding"]["model"]


def _domaines_autorises() -> set[str]:
    return corpus_utils.domaines_autorises()


# ---------------------------------------------------------------------------
# Les 9 controles
# ---------------------------------------------------------------------------


def c1_couverture() -> Resultat:
    details: list[str] = []
    vides: list[str] = []
    for d in DOMAINES_CONFORMITE:
        n = _compte(
            "select count(*) from content_embeddings where source_type='legal_texts' and domaine=:d",
            d=d,
        )
        details.append(f"  content_embeddings / legal_texts / {d:26} {n:>6}")
        if n == 0:
            vides.append(d)
    for d in DOMAINES_ADMIN:
        n = _compte(
            "select count(*) from content_embeddings "
            "where source_type='administrative_guides' and domaine=:d",
            d=d,
        )
        details.append(f"  content_embeddings / admin_guides  / {d:26} {n:>6}")
        if n == 0:
            vides.append(d)
    return Resultat(
        1,
        "Couverture par domaine",
        KO if vides else OK,
        details + ([f"Domaines sans aucun chunk : {vides}"] if vides else []),
    )


def c2_valide_sans_chunk() -> Resultat:
    details: list[str] = []
    manquants: list[str] = []
    for table, st in (("legal_texts", "legal_texts"), ("administrative_guides", "administrative_guides")):
        n = _compte(
            f"select count(*) from {table} t where t.statut_contenu='valide_humain' "
            f"and not exists (select 1 from content_embeddings e "
            f"where e.source_type=:s and e.source_id = t.id::text)",
            s=st,
        )
        tot = _compte(f"select count(*) from {table} where statut_contenu='valide_humain'")
        details.append(f"  {table:26} {n:>6} valide(s) sans chunk  /  {tot} valide(s) au total")
        if n:
            manquants.append(f"{table} ({n})")
    return Resultat(
        2,
        "Lignes 'valide_humain' sans chunk",
        WARN if manquants else OK,
        details + ([f"Sans chunk alors dealers validees : {manquants}"] if manquants else []),
    )


def c3_continuite_chunk_index() -> Resultat:
    details: list[str] = []
    mauvais: list[str] = []
    r = _q(
        "select e.source_type, e.source_id, min(e.chunk_index) as mini, max(e.chunk_index) as maxi, "
        "count(*) as n from content_embeddings e group by 1,2 having min(e.chunk_index) <> 0 "
        "or max(e.chunk_index) <> count(*) - 1"
    )
    for st, sid, mini, maxi, n in r:
        mauvais.append(f"{st}/{sid[:8]} mini={mini} maxi={maxi} n={n}")
    r2 = _q(
        "select e.source_type, e.source_id, e.chunk_index, count(*) as c from content_embeddings e "
        "group by 1,2,3 having count(*) > 1"
    )
    doublons = [f"{st}/{sid[:8]}/idx={i}" for st, sid, i, _ in r2]
    details.append(f"  {len(r)} source(s) avec un trou dans chunk_index")
    details.append(f"  {len(r2)} triplet(s) (source_type, source_id, chunk_index) duplique(s)")
    if mauvais or doublons:
        details += [f"  {m}" for m in mauvais[:10]] + [f"  {d}" for d in doublons[:10]]
    return Resultat(
        3,
        "Continuité de chunk_index (0..n-1, pas de doublon)",
        KO if mauvais or doublons else OK,
        details,
    )


def c4_orphelins() -> Resultat:
    details: list[str] = []
    total = 0
    for st, table in (("legal_texts", "legal_texts"), ("administrative_guides", "administrative_guides")):
        n = _compte(
            "select count(*) from (select distinct e.source_id from content_embeddings e "
            "where e.source_type=:s and not exists "
            "(select 1 from " + table + " t where t.id::text = e.source_id)) x",
            s=st,
        )
        details.append(f"  {st:26} {n:>6} source_id(s) sans ligne source")
        total += n
    return Resultat(
        4,
        "Orphelins (embeddings dont la source n'existe plus)",
        WARN if total else OK,
        details,
    )


def c5_modele() -> Resultat:
    attendu = _modele_embedding()
    r = _q("select modele_utilise, count(*) from content_embeddings group by 1 order by 2 desc")
    details = [f"  modele configure : {attendu}"]
    for m, n in r:
        details.append(f"  {str(m):34} {n:>6} chunk(s)")
    perimes = [m for m, _ in r if m != attendu]
    return Resultat(
        5,
        "Modèle d'embedding",
        WARN if perimes else OK,
        details
        + ([f"  ATTENTION : {len(perimes)} autre(s) modele(s) en base -> re-embedding requis"] if perimes else []),
    )


def c6_vecteurs() -> Resultat:
    details: list[str] = []
    n_null = _compte("select count(*) from content_embeddings where embedding is null")
    r = _q(
        "select distinct vector_dims(embedding) from content_embeddings "
        "where embedding is not null order by 1"
    )
    dims = [x[0] for x in r]
    total = _compte("select count(*) from content_embeddings")
    details.append(f"  embeddings nuls          : {n_null}")
    details.append(f"  dimension(s) presente(s) : {dims if dims else 'aucune'}")
    details.append(f"  total                    : {total}")
    if len(dims) > 1:
        details.append(
            f"  ATTENTION : {len(dims)} dimensions melangees -> une recherche cosine "
            f"renverrait des resultats arbitraires"
        )
    try:
        # pgvector refuse de stocker un vecteur nul, mais on verifie quand
        # meme : un vecteur de zéros s'écrit '[0,0,...]' comme texte.
        n_zero = _compte(
            "select count(*) from content_embeddings "
            "where embedding is not null and embedding::text like '[0,%'"
        )
        details.append(f"  vecteur(s) nul(s)        : {n_zero}")
    except Exception:  # noqa: BLE001
        details.append("  vecteur(s) nul(s)        : verification non applicable")
    return Resultat(
        6,
        "Integrite des vecteurs",
        KO if (n_null or not dims or len(dims) > 1) else OK,
        details,
    )


def c7_contrainte_domaines() -> Resultat:
    autorises = _domaines_autorises()
    if not autorises:
        return Resultat(
            7,
            "Contrainte ck_content_embeddings_domaine",
            KO,
            ["  INTROUVABLE sur content_embeddings : verifie la migration 6f1a2c9d3e5b"],
        )
    r = _q("select distinct domaine from content_embeddings")
    presents = {x[0] for x in r}
    hors = sorted(presents - autorises)
    manquants = [d for d in DOMAINES_CONFORMITE if d not in autorises]
    details = [
        f"  valeurs autorisees : {len(autorises)}",
        f"  {', '.join(sorted(autorises))}",
        f"  valeurs presentes  : {len(presents)}",
    ]
    if hors:
        details.append(f"  HORS CONTRAINTE (incoherent) : {hors}")
    if manquants:
        details.append(
            f"  REFUSES a l'insertion (le chunking echouerait) : {manquants}"
        )
    return Resultat(
        7,
        "Contrainte ck_content_embeddings_domaine",
        KO if hors else (WARN if manquants else OK),
        details,
    )


def c8_jamais_validee_humainement() -> Resultat:
    """Trace du contournement `collect_compliance.py --valider-automatique`.

    La trace est le fichier `scripts/data/auto_valide_humain.json` ecrit par
    ce script-la, PAS la colonne `derniere_verification` : verifie le
    26/09/2026, la seule ecriture de cette colonne dans tout le depot est
    `jal_reference_service.py:82` -- la validation humaine de legal_texts ne
    la remplit pas. Les 240 lignes deja validees l'ont donc toutes a NULL,
    et utiliser cette colonne comme trace donnerait un faux positif sur tout
    l'historique."""
    details: list[str] = []
    trace = _TRACE_AUTO_VALIDATION
    if not trace.exists():
        return Resultat(
            8,
            "Lignes validees automatiquement (trace: auto_valide_humain.json)",
            OK,
            ["  Aucune auto-validation enregistree : le garde-fou a ete respecte."],
        )
    try:
        contenu = json.loads(trace.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return Resultat(8, "Lignes validees automatiquement", WARN, [f"  Trace illisible : {exc}"])

    total = 0
    for entree in contenu:
        table = entree.get("table", "?")
        ids = entree.get("ids", [])
        quand = entree.get("quand", "?")
        encore_valides = 0
        if ids:
            encore_valides = _compte(
                f"select count(*) from {table} where id = any("
                f"cast(:ids as uuid[])) and statut_contenu = 'valide_humain'",
                ids="{" + ",".join(ids) + "}",
            )
        total += len(ids)
        details.append(
            f"  {table:26} {len(ids):>6} ligne(s) basee(s) le {quand}"
            f"  -> {encore_valides} encore en valide_humain"
        )
    return Resultat(
        8,
        "Lignes validees automatiquement (trace: auto_valide_humain.json)",
        WARN,
        details
        + [
            "  Ces textes n'ont PAS ete relus par un humain et sont desormais",
            "  cherchables par les agents. Contenu potentiellement non pertinent.",
            "  A REVERTIR apres la collecte : repasser ces lignes en",
            "  'extrait_automatique' avec le script de retour en arriere.",
        ],
    )


def c9_attente_validation() -> Resultat:
    details: list[str] = []
    total = 0
    for table in ("legal_texts", "administrative_guides"):
        n = _compte(f"select count(*) from {table} where statut_contenu='extrait_automatique'")
        details.append(f"  {table:26} {n:>6} ligne(s) en attente de validation humaine")
        total += n
    return Resultat(
        9,
        "Lignes en attente de validation (non chunkees par design)",
        WARN if total else OK,
        details
        + (["  Valide sur /admin/legal-texts et /admin/administrative-guides, puis",
            "  relance chunk_and_embed_compliance.py --executer"] if total else []),
    )


def c10_smoke_test() -> Resultat:
    """1 recherche vectorielle reelle par domaine de conformite."""
    from agents.ingestion.embedding_service import embed_texts
    from backend.shared.database import SessionLocal
    from backend.shared.knowledge_base.services.content_embeddings_service import (
        search_similar_chunks,
    )

    requetes = {
        "rgpd": "registre des traitements et base legale des donnees personnelles",
        "ai_act": "classification de risque des systemes d'intelligence artificielle",
        "secteur_healthtech": "obligations fabricant dispositif medical",
        "secteur_fintech": "agrement et agregateur de services de paiement",
        "certification_secnumcloud": "exigences de securite des donnees de l'information",
    }
    details: list[str] = []
    vides: list[str] = []
    db = SessionLocal()
    try:
        for d, q in requetes.items():
            try:
                emb = embed_texts([q])[0]
            except Exception as exc:  # noqa: BLE001
                details.append(f"  {d:26} ERREUR embed : {type(exc).__name__}: {exc}"[:200])
                vides.append(d)
                continue
            try:
                chunks = search_similar_chunks(db, domaine=d, query_embedding=emb, top_k=3)
            except Exception as exc:  # noqa: BLE001
                details.append(f"  {d:26} ERREUR recherche : {type(exc).__name__}: {exc}"[:200])
                vides.append(d)
                continue
            if chunks:
                apercu = chunks[0].chunk_texte[:90].replace("\n", " ")
                details.append(f"  {d:26} {len(chunks)} chunk(s)  top1 : {apercu}...")
            else:
                details.append(f"  {d:26} 0 chunk  <-- l'agent n'obtiendra rien")
                vides.append(d)
    finally:
        db.close()
    return Resultat(
        10,
        "Smoke test (recherche vectorielle reelle)",
        KO if vides else OK,
        details + ([f"  Sans resultat pour : {vides}"] if vides else ["  Tous les domaines repondent."]),
    )


# ---------------------------------------------------------------------------
# Diagnostic : pourquoi un domaine est-il vide ?
# ---------------------------------------------------------------------------


def _diagnostic() -> None:
    print("\n" + "=" * 90)
    print("DIAGNOSTIC — pour chaque domaine vide, ou est le pipeline bloque ?")
    print("=" * 90)
    for st, table, domaines in (
        ("legal_texts", "legal_texts", DOMAINES_CONFORMITE),
        ("administrative_guides", "administrative_guides", DOMAINES_ADMIN),
    ):
        n_chunks = _compte("select count(*) from content_embeddings where source_type=:s", s=st)
        if n_chunks and all(
            _compte("select count(*) from content_embeddings where source_type=:s and domaine=:d", s=st, d=d)
            for d in domaines
        ):
            continue
        print(f"\n--- {st} (domaine de la table : colonne domaine de legal_texts "
              f"pour le 1er, columna 'domaine' pour le 2e) ---")
        autorises = _domaines_autorises()
        for d in domaines:
            chunks = _compte(
                "select count(*) from content_embeddings where source_type=:s and domaine=:d", s=st, d=d
            )
            if chunks:
                print(f"  {d:28} {chunks:>6} chunk(s)   OK")
                continue
            if table == "legal_texts":
                src = _compte(
                    "select count(*) from legal_texts where domaine_reglementaire=:d", d=d
                )
            else:
                src = _compte("select count(*) from administrative_guides where domaine=:d", d=d)
            etape = []
            if src == 0:
                etape.append("1. PAS COLLECTE -> collect_compliance.py --executer")
            else:
                valide = _compte(
                    f"select count(*) from {table} where "
                    + ("domaine_reglementaire" if table == "legal_texts" else "domaine")
                    + f"=:d and statut_contenu='valide_humain'",
                    d=d,
                )
                etape.append(f"1. {src} ligne(s) collectee(s)")
                if valide == 0:
                    etape.append("2. AUCUNE VALIDEE -> /admin/... ou --valider-automatique")
                else:
                    etape.append(f"2. {valide} ligne(s) validee(s)")
                etape.append("3. PAS CHUNKE -> chunk_and_embed_compliance.py --executer")
            if d not in autorises:
                etape.insert(0, f"0. CHECK CONSTRAINT refuse '{d}' -> alembic upgrade d4e5f6a7b8c9")
            for e in etape:
                print(f"  {d:28} {e}")


# ---------------------------------------------------------------------------


def run(args: argparse.Namespace) -> int:
    print("=" * 90)
    print("VERIFICATION DU CORPUS — lecture seule, aucune ecriture")
    print("=" * 90)
    for t in _TABLES:
        try:
            print(f"  {t:26} {_compte(f'select count(*) from {t}'):>6} ligne(s)")
        except Exception as exc:  # noqa: BLE001
            print(f"  {t:26} ERREUR : {exc}")

    controles = [c1_couverture, c2_valide_sans_chunk, c3_continuite_chunk_index,
                 c4_orphelins, c5_modele, c6_vecteurs, c7_contrainte_domaines,
                 c8_jamais_validee_humainement, c9_attente_validation]
    if args.smoke_test:
        controles.append(c10_smoke_test)

    resultats: list[Resultat] = []
    for fn in controles:
        try:
            r = fn()
        except Exception as exc:  # noqa: BLE001
            r = Resultat(0, fn.__name__, KO, [f"  Le controle a leve : {type(exc).__name__}: {exc}"])
        resultats.append(r)
        print("\n" + "-" * 90)
        print(f"[{r.numero:>2}] {r.titre}  ->  {r.statut}")
        for d in r.details:
            print(d)

    _diagnostic()

    print("\n" + "=" * 90)
    n_ok = sum(1 for r in resultats if r.statut == OK)
    n_warn = sum(1 for r in resultats if r.statut == WARN)
    n_ko = sum(1 for r in resultats if r.statut == KO)
    print(f"RESUME : {n_ok} OK, {n_warn} WARN, {n_ko} KO")
    print("=" * 90)
    return 1 if n_ko else 0


def main() -> None:
    p = argparse.ArgumentParser(description="Verifie le corpus documentaire (lecture seule).")
    p.add_argument(
        "--smoke-test",
        action="store_true",
        help="1 recherche vectorielle reelle par domaine (1 appel Groq par domaine).",
    )
    sys.exit(run(p.parse_args()))


if __name__ == "__main__":
    main()
