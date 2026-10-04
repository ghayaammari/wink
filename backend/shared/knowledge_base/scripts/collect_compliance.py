"""Orchestrateur de collecte — Périmètre CONFORMITÉ (EPIC-03).

Lance les 7 collecteurs de conformité dans un ordre choisi, avec un
préliminaire bloquant, une isolation par collecteur, des compteurs avant /
après et un récapitulatif. Remplace 7 commandes `python -m ...` lancées à la
main, dont l'ordre importe (voir ORDRE ci-dessous).

Lancement :
    python -m backend.shared.knowledge_base.scripts.collect_compliance
    python -m backend.shared.knowledge_base.scripts.collect_compliance --executer
    python -m backend.shared.knowledge_base.scripts.collect_compliance --executer --seulement collect_ai_act_articles

Dry-run par défaut : sans `--executer` rien n'est collecté, seul le plan est
affiché. `--executer` collecte pour de vrai.

ORDRE DES COLLECTEURS — le moins coûteux d'abord
------------------------------------------------
3 des 7 ne font AUCUN appel LLM (filtre + classification 100 % heuristiques,
ou domaine fixé par le fichier scraper). Ils passent d'abord : gratuits, et
leur résultat est acquis même si le quota Groq journalier tombe plus loin.
Viennent ensuite les 4 appelants LLM, du moins cher au plus cher, pour que
le plus gros (AI Act, ~119 articles) soit le DERNIER : s'il échoue, tout le
reste est déjà en base et il suffit de relancer celui-là.

Ce que ce script NE fait pas
----------------------------
- Il n'auto-valide RIEN par défaut. Tout arrive en `extrait_automatique`,
  comme le veut le design : la relecture humaine est l'unique filtre avant
  qu'un texte devienne cherchable par un agent
  (voir collect_administrative_guides.py:10-11). `--valider-automatique` (qui
  exige aussi `--j-ai-lu`) est un contournement explicite, tracé, et
  reserved au remplissage rapide d'une base de dev — lire la section
  correspondante avant de s'en servir.
- Il ne fait aucun chunking. C'est `chunk_and_embed_compliance.py`.
- Il n'appelle aucun LLM lui-même : chaque appel Groq passe par le service de
  structuration du domaine concerné, qui gère son propre batching.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sqlalchemy import text

from backend.shared.database import SessionLocal, engine
from backend.shared.knowledge_base.scripts import _corpus_utils as corpus_utils

# ---------------------------------------------------------------------------
# Registre
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Collecteur:
    nom: str
    module: str
    table_cible: str
    domaines: tuple[str, ...]
    llm: bool
    variables_env: tuple[str, ...] = ()
    resume: str = ""  # doc de la reprise geree en interne par le script


# L'ordre de cette liste EST l'ordre d'execution. Ne pas reordonner sans
# relire la docstring de module.
COLLECTEURS: tuple[Collecteur, ...] = (
    Collecteur(
        nom="collect_administrative_guides",
        module="backend.shared.knowledge_base.scripts.collect_administrative_guides",
        table_cible="administrative_guides",
        domaines=("pacte_fondateurs", "pre_depot", "statuts", "tarifs", "annonce_legale"),
        llm=False,
        resume="",
    ),
    Collecteur(
        nom="collect_mdr_articles",
        module="backend.shared.knowledge_base.scripts.collect_mdr_articles",
        table_cible="legal_texts",
        domaines=("secteur_healthtech",),
        llm=False,
        resume="list_article_numeros() exclut les articles deja collectes",
    ),
    Collecteur(
        nom="collect_rgpd_articles",
        module="backend.shared.knowledge_base.scripts.collect_rgpd_articles",
        table_cible="legal_texts",
        domaines=("rgpd",),
        llm=False,
        variables_env=("LEGIFRANCE_CLIENT_ID", "LEGIFRANCE_CLIENT_SECRET"),
        resume="idempotent (upsert par code_source + article_numero)",
    ),
    Collecteur(
        nom="collect_secnumcloud_guides",
        module="backend.shared.knowledge_base.scripts.collect_secnumcloud_guides",
        table_cible="legal_texts",
        domaines=("certification_secnumcloud",),
        llm=True,
        variables_env=("GROQ_API_KEY",),
    ),
    Collecteur(
        nom="collect_rgpd_guides",
        module="backend.shared.knowledge_base.scripts.collect_rgpd_guides",
        table_cible="legal_texts",
        domaines=("rgpd",),
        llm=True,
        variables_env=("GROQ_API_KEY",),
    ),
    Collecteur(
        nom="collect_secteur_fintech_articles",
        module="backend.shared.knowledge_base.scripts.collect_secteur_fintech_articles",
        table_cible="legal_texts",
        domaines=("secteur_fintech",),
        llm=True,
        variables_env=("LEGIFRANCE_CLIENT_ID", "LEGIFRANCE_CLIENT_SECRET", "GROQ_API_KEY"),
    ),
    Collecteur(
        nom="collect_ai_act_articles",
        module="backend.shared.knowledge_base.scripts.collect_ai_act_articles",
        table_cible="legal_texts",
        domaines=("ai_act",),
        llm=True,
        variables_env=("GROQ_API_KEY",),
        resume="commit par lot + list_article_numeros() : relancer apres un 429 est normal",
    ),
)

# Domaines que les 6 collecteurs legal_texts/ecriront dans content_embeddings
# au moment du chunking. Doivent etre acceptes par ck_content_embeddings_domaine.
DOMAINES_CHUNKABLES = (
    "rgpd",
    "ai_act",
    "secteur_fintech",
    "secteur_healthtech",
    "certification_secnumcloud",
)

_TABLES_SUIVIES = ("legal_texts", "administrative_guides")


# ---------------------------------------------------------------------------
# Preliminaire
# ---------------------------------------------------------------------------


def _colonnes(table: str) -> set[str]:
    return corpus_utils.colonnes(table)


def _domaines_embeddings_autorises() -> set[str]:
    return corpus_utils.domaines_autorises()


def verifier_prerequis(collecteurs: list[Collecteur]) -> list[str]:
    """Bloque le demarrage si un prealable manque. Retourne la liste des
    problemes (vide = tout va bien). Chaque message est actionnable."""
    problemes: list[str] = []

    for c in collecteurs:
        for var in c.variables_env:
            if not os.environ.get(var, "").strip():
                problemes.append(
                    f"{c.nom} : variable d'environnement {var} absente "
                    f"(renseigne-la dans backend/.env)"
                )

    # GROQ_API_KEYS suffit (liste par virgules) : key_pool.py la fusionne.
    if any(c.llm for c in collecteurs):
        if not os.environ.get("GROQ_API_KEY", "").strip() and not os.environ.get(
            "GROQ_API_KEYS", ""
        ).strip():
            problemes.append(
                "Aucun collecteur ne peut appeler Groq : ni GROQ_API_KEY ni "
                "GROQ_API_KEYS n'est renseigne dans backend/.env"
            )

    if any(c.table_cible == "legal_texts" for c in collecteurs):
        if "type_source" not in _colonnes("legal_texts"):
            problemes.append(
                "legal_texts.type_source ABSENT de la base. Les 6 collecteurs "
                "legal_texts echouent sur UndefinedColumn (colonne mappee NOT NULL "
                "dans le modele). Applique d'abord : alembic upgrade d4e5f6a7b8c9"
            )

    if any(c.table_cible == "administrative_guides" for c in collecteurs):
        if not corpus_utils.table_existe("administrative_guides"):
            problemes.append(
                "Table administrative_guides ABSENTE. Applique d'abord : "
                "alembic upgrade e9f0a1b2c3d4"
            )

    autorises = _domaines_embeddings_autorises()
    if autorises:
        manquants = [d for d in DOMAINES_CHUNKABLES if d not in autorises]
        if manquants:
            problemes.append(
                f"ck_content_embeddings_domaine refuse encore {manquants} : "
                f"le chunking echouerait sur un CheckViolation. Applique d'abord : "
                f"alembic upgrade d4e5f6a7b8c9"
            )
    else:
        problemes.append(
            "ck_content_embeddings_domaine introuvable sur content_embeddings : "
            "verifie que la migration 6f1a2c9d3e5b a bien ete appliquee"
        )

    return problemes


# ---------------------------------------------------------------------------
# Comptage / etat
# ---------------------------------------------------------------------------


def _compter(table: str) -> int:
    with engine.connect() as conn:
        return conn.execute(text(f"select count(*) from {table}")).scalar()


def _compter_par_statut(table: str) -> dict[str, int]:
    with engine.connect() as conn:
        return {
            r[0]: r[1]
            for r in conn.execute(text(f"select statut_contenu, count(*) from {table} group by 1"))
        }


def _ids_connus(table: str) -> set[str]:
    with engine.connect() as conn:
        return {str(r[0]) for r in conn.execute(text(f"select id from {table}"))}


def _ids_en_attente(table: str) -> list[str]:
    with engine.connect() as conn:
        return [
            str(r[0])
            for r in conn.execute(
                text(f"select id from {table} where statut_contenu = 'extrait_automatique'")
            )
        ]


# ---------------------------------------------------------------------------
# Auto-validation (optionnel, trace, double opt-in)
# ---------------------------------------------------------------------------


_TRACE_AUTO_VALIDATION = (
    Path(__file__).parent / "data" / "auto_valide_humain.json"
)


def basculer_en_valide_humain(nouveaux: dict[str, list[str]]) -> dict[str, int]:
    """Bascule en `valide_humain` UNIQUEMENT les lignes creees par ce run.

    `nouveaux` : {table: [ids des lignes absentes avant le run]}. Les lignes
    qui existaient deja ne sont jamais touchees -- une ligne deja validee ne
    peut pas etre de-valuee, et une ligne restee en `extrait_automatique`
    avant ce run reste telle quelle.

    TRACABILITE. La premiere version de cette fonction laissait
    `derniere_verification` a NULL en pretendant que c'etait la trace. C'est
    FAUX, verifie le 26/09/2026 : la seule ecriture de cette colonne dans tout
    le depot est `jal_reference_service.py:82` -- ni le routeur de validation
    de `legal_texts` ni celui d'`administrative_guides` ne la remplissent.
    Les 240 lignes deja validees de la base l'ont donc toutes a NULL, et la
    colonne ne distingue pas "valide automatiquement" de "valide par un humain
    sans date". `administrative_guides` n'a meme pas la colonne.

    La trace est donc un fichier : `scripts/data/auto_valide_humain.json`,
    liste des ids baseses par ce run, que `verify_corpus.py` relit. Fiable,
    effacable, et ne pretend pas que la base sait ce qu'elle ne sait pas.

    A REVERTIR apres la collecte (contournement d'un garde-fou deliberé,
    demande le 26/09/2026 pour un remplissage rapide de base de dev)."""
    bascule: dict[str, int] = {}
    trace: list[dict[str, str]] = []
    for table, ids in nouveaux.items():
        if not ids:
            bascule[table] = 0
            continue
        with engine.begin() as conn:
            nb = conn.execute(
                text(
                    f"update {table} set statut_contenu = 'valide_humain' "
                    f"where id = any(cast(:ids as uuid[])) "
                    f"and statut_contenu = 'extrait_automatique'"
                ),
                {"ids": "{" + ",".join(ids) + "}"},
            ).rowcount
        bascule[table] = nb
        trace.append(
            {
                "table": table,
                "quand": datetime.now().isoformat(timespec="seconds"),
                "basculees": str(nb),
                "ids": ids,
            }
        )

    existant: list = []
    if _TRACE_AUTO_VALIDATION.exists():
        try:
            existant = json.loads(_TRACE_AUTO_VALIDATION.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            existant = []
    _TRACE_AUTO_VALIDATION.parent.mkdir(parents=True, exist_ok=True)
    _TRACE_AUTO_VALIDATION.write_text(
        json.dumps(existant + trace, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return bascule


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------


@dataclass
class Resultat:
    nom: str
    statut: str  # OK | ERREUR | IGNORE
    detail: str
    duree: float
    avant: int = 0
    apres: int = 0
    domaines: tuple[str, ...] = field(default_factory=tuple)
    # Reprise doc du collecteur, recopiee ici parce que le printing de
    # l'erreur la consomme -- une premiere version ne l'avait pas et
    # l'AttributeError sur `r.resume` a tue l'orchestrateur EN PLEIN au
    # moment ou il reportait l'echec d'un collecteur, c'est-a-dire
    # exactement la situation que l'isolation existe pour empecher
    # (constate le 26/09/2026 sur collect_mdr_articles).
    resume: str = ""


def _executer_collecteur(c: Collecteur, pause_llm: float) -> Resultat:
    avant = _compter(c.table_cible)
    debut = time.monotonic()
    try:
        module = importlib.import_module(c.module)
        module.run()
        statut, detail = "OK", ""
    except Exception as exc:  # noqa: BLE001 -- isolation volontaire
        statut = "ERREUR"
        detail = f"{type(exc).__name__}: {exc}".replace("\n", " ")[:300]
    duree = time.monotonic() - debut
    apres = _compter(c.table_cible)
    if statut == "OK" and apres == avant:
        statut = "IGNORE"
        detail = detail or "aucune nouvelle ligne"
    if c.llm and statut != "ERREUR" and pause_llm > 0:
        time.sleep(pause_llm)
    return Resultat(
        nom=c.nom,
        statut=statut,
        detail=detail,
        duree=duree,
        avant=avant,
        apres=apres,
        domaines=c.domaines,
        resume=c.resume,
    )


def _afficher_plan(collecteurs: list[Collecteur]) -> None:
    print("=== PLAN DE COLLECTE (dry-run, rien n'est ecrit) ===\n")
    for i, c in enumerate(collecteurs, 1):
        prereq = ", ".join(c.variables_env) or "aucune"
        print(f"[{i}/{len(collecteurs)}] {c.nom}")
        print(f"      table     : {c.table_cible}")
        print(f"      domaines  : {', '.join(c.domaines)}")
        print(f"      LLM       : {'oui' if c.llm else 'non'}")
        print(f"      .env      : {prereq}")
        if c.resume:
            print(f"      reprise   : {c.resume}")
    print("\nRelance avec --executer pour collecter.")


def _afficher_recap(resultats: list[Resultat], avant: dict[str, int], apres: dict[str, int]) -> None:
    print("\n" + "=" * 78)
    print("RECAPITULATIF")
    print("=" * 78)
    for r in resultats:
        icone = {"OK": "OK     ", "IGNORE": "IGNORE ", "ERREUR": "ERREUR "}[r.statut]
        delta = r.apres - r.avant
        ligne = f"  {icone} {r.nom:32} +{delta:<5} {r.duree:6.1f}s  {r.detail}"
        print(ligne)
    print("-" * 78)
    print(f"{'TABLE':<34}{'AVANT':>8}{'APRES':>8}{'DELTA':>8}")
    for t in _TABLES_SUIVIES:
        if t in avant:
            print(f"{t:<34}{avant[t]:>8}{apres.get(t, 0):>8}{apres.get(t, 0) - avant[t]:>+8}")
    n_ok = sum(1 for r in resultats if r.statut == "OK")
    n_erreur = sum(1 for r in resultats if r.statut == "ERREUR")
    n_ignore = sum(1 for r in resultats if r.statut == "IGNORE")
    print(f"\n{n_ok} OK, {n_ignore} ignore(s), {n_erreur} erreur(s)")


def _afficher_a_valider() -> None:
    print("\n" + "=" * 78)
    print("A VALIDER AVANT CHUNKING")
    print("=" * 78)
    for t in _TABLES_SUIVIES:
        try:
            statuts = _compter_par_statut(t)
        except Exception:
            continue
        en_attente = statuts.get("extrait_automatique", 0)
        if en_attente:
            print(f"  {t}: {en_attente} ligne(s) en 'extrait_automatique'")
    print(
        "\n  /admin/legal-texts          (legal_texts)\n"
        "  /admin/administrative-guides (administrative_guides)"
    )
    print(
        "\n  chunk_and_embed_compliance.py ne traite QUE les lignes "
        "'valide_humain' :\n  sans validation, il ne produira aucun chunk et "
        "les agents resteront muets."
    )


def run(args: argparse.Namespace) -> int:
    collecteurs = list(COLLECTEURS)
    if args.seulement:
        voulus = set(args.seulement)
        collecteurs = [c for c in collecteurs if c.nom in voulus]
        inconnus = voulus - {c.nom for c in collecteurs}
        if inconnus:
            print(f"Collecteur(s) inconnu(s) : {sorted(inconnus)}", file=sys.stderr)
            return 2
    if args.ignorer:
        ignores = set(args.ignorer)
        collecteurs = [c for c in collecteurs if c.nom not in ignores]

    if not collecteurs:
        print("Aucun collecteur selectionne.", file=sys.stderr)
        return 2

    if not args.executer:
        _afficher_plan(collecteurs)
        return 0

    print("=== PRELIMINAIRE ===")
    problemes = verifier_prerequis(collecteurs)
    if problemes:
        print("\nPrealable manquant — aucune collecte lancee :\n")
        for p in problemes:
            print(f"  - {p}")
        print("\nCorrige les points ci-dessus puis relance. Rien n'a ete ecrit.")
        return 1
    print("OK — .env, colonnes et contraintes sont en place.\n")

    if (args.valider_automatique or args.valider_en_attente) and not args.j_ai_lu:
        print(
            "--valider-automatique / --valider-en-attente exigent aussi --j-ai-lu.\n"
            "  Ces options contournent la relecture humaine obligatoire et rendent\n"
            "  des textes potentiellement non pertinents cherchables par un agent.\n"
            "  Les ids baseses sont traces dans\n"
            "  backend/shared/knowledge_base/scripts/data/auto_valide_humain.json",
            file=sys.stderr,
        )
        return 2

    avant = {t: _compter(t) for t in _TABLES_SUIVIES}
    ids_avant = {t: _ids_connus(t) for t in _TABLES_SUIVIES}

    print("=== ETAT AVANT ===")
    for t in _TABLES_SUIVIES:
        if t in avant:
            st = _compter_par_statut(t)
            print(f"  {t:26} {avant[t]:>5} ligne(s)  {st}")
    print()

    resultats: list[Resultat] = []
    for i, c in enumerate(collecteurs, 1):
        print("-" * 78)
        print(f"[{i}/{len(collecteurs)}] {c.nom}  (domaines : {', '.join(c.domaines)})")
        r = _executer_collecteur(c, args.pause_llm)
        resultats.append(r)
        marque = {"OK": "OK", "IGNORE": "IGNORE", "ERREUR": "ERREUR"}[r.statut]
        print(f"  -> {marque}  +{r.apres - r.avant} ligne(s)  ({r.duree:.1f}s)")
        if r.detail:
            print(f"     {r.detail}")
            if r.statut == "ERREUR" and r.resume:
                print(f"     Reprise possible : {r.resume}")
        sys.stdout.flush()

    apres = {t: _compter(t) for t in _TABLES_SUIVIES}
    _afficher_recap(resultats, avant, apres)

    if args.valider_automatique or args.valider_en_attente:
        print("\n" + "=" * 78)
        print("AUTO-VALIDATION — contournement du garde-fou de relecture humaine")
        print("=" * 78)
        if args.valider_en_attente:
            # Les collecteurs sont idempotents : relancer ne cree rien de
            # neuf, donc le basculement par provenance de run ne trouve
            # presque rien. Ce mode bascule TOUT ce qui est en attente,
            # y compris les lignes antérieures a ce run.
            print(
                "  Mode --valider-en-attente : TOUTES les lignes en "
                "'extrait_automatique',\n  y compris celles creees avant ce "
                "run. A utiliser une fois, pour un remplissage rapide de base de dev."
            )
            nouveaux = {
                t: _ids_en_attente(t) for t in _TABLES_SUIVIES
            }
        else:
            print(
                "  Mode --valider-automatique : uniquement les lignes creees "
                "par CE run.\n  (peu efficace si les collecteurs ont deja ete "
                "relances : ils sont idempotents, ils ne creent plus rien.)"
            )
            nouveaux = {
                t: sorted(_ids_connus(t) - ids_avant[t]) for t in _TABLES_SUIVIES
            }
        bascule = basculer_en_valide_humain(nouveaux)
        total = 0
        for t, n in bascule.items():
            print(f"  {t:26} {n:>5} ligne(s) basculee(s) en valide_humain")
            total += n
        print(f"\n  Total : {total} ligne(s). A REVERTIR apres la collecte.")
        print(f"  Trace des ids baseses : {_TRACE_AUTO_VALIDATION}")
        print(
            "  (`derniere_verification` n'est PAS une trace : la validation humaine\n"
            "  ne la remplit pas non plus, voir la docstring de basculer_en_valide_humain.)"
        )

    _afficher_a_valider()
    return 1 if any(r.statut == "ERREUR" for r in resultats) else 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Orchestre les 7 collecteurs de conformite (EPIC-03).",
    )
    parser.add_argument(
        "--executer",
        action="store_true",
        help="Collecte pour de vrai. Sans ce flag : dry-run (plan affiche, rien n'est ecrit).",
    )
    parser.add_argument(
        "--seulement",
        nargs="+",
        metavar="NOM",
        help="N'execute que ces collecteurs (dans l'ordre du registre).",
    )
    parser.add_argument(
        "--ignorer",
        nargs="+",
        metavar="NOM",
        help="Saute ces collecteurs.",
    )
    parser.add_argument(
        "--pause-llm",
        type=float,
        default=20.0,
        help="Pause en secondes entre deux collecteurs qui utilisent Groq (defaut: 20).",
    )
    parser.add_argument(
        "--valider-automatique",
        action="store_true",
        help=(
            "Bascule en 'valide_humain' les lignes creees par CE run uniquement. "
            "Contournement du garde-fou de relecture humaine : exige --j-ai-lu. "
            "A REVERTIR apres la collecte."
        ),
    )
    parser.add_argument(
        "--valider-en-attente",
        action="store_true",
        help=(
            "Bascule en 'valide_humain' TOUTES les lignes en "
            "'extrait_automatique', y compris celles creees avant ce run. "
            "Exige --j-ai-lu. C'est LE mode a utiliser apres plusieurs "
            "relances de collecte : les collecteurs etant idempotents, "
            "--valider-automatique ne trouve alors plus rien a basculer. "
            "A REVERTIR apres la collecte."
        ),
    )
    parser.add_argument(
        "--j-ai-lu",
        action="store_true",
        help="Confirmation explicite requise par les options --valider-*.",
    )
    args = parser.parse_args()
    sys.exit(run(args))


if __name__ == "__main__":
    main()
