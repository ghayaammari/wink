"""C-01 (complétude des mentions légales) sur les statuts RÉELS du coffre-fort, avec le VRAI modèle.

Lancer :
    python agents/document_audit_agent/tests/valider_completude_sur_coffre_fort.py --limite 2
    python agents/document_audit_agent/tests/valider_completude_sur_coffre_fort.py --mutation
    python agents/document_audit_agent/tests/valider_completude_sur_coffre_fort.py --cache-base

`--cache-base` : relit/écrit les jugements dans la table `cache_jugements_audit` au lieu
d'un cache en mémoire. Un relancement coûte alors 0 jeton (le compte gratuit Groq plafonne
à 200 000 jetons PAR JOUR : un statuts de 51 blocs en consomme ~25 000). À éviter quand on
veut observer la variabilité du modèle : on relirait toujours le même jugement.

Appelle Groq : chaque statuts coûte ~5 appels (lots d'articles + gravité). Le
compte gratuit plafonne en jetons par minute, la reprise sur 429 peut donc rendre
l'exécution lente : commencer par `--limite 2`.

Deux questions distinctes :
1. FAUX POSITIFS — sur un statuts généré (donc complet), que juge-t-il absent ?
   Chaque obligation est listée avec la section qui la couvre, ou ABSENTE : c'est
   ce qui permet de relire le jugement du modèle, pas seulement ses alarmes.
2. DÉTECTION (`--mutation`) — on retire EN MÉMOIRE l'article qui couvre une
   obligation et on relance : le contrôle doit la signaler. Sans ce test, « zéro
   anomalie » ne prouve pas que le contrôle fonctionne (il pourrait ne rien voir).

Sortie brute : docs/analyse-explication-document/audit-completude-coffre-fort-sortie.md
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.chdir(RACINE)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(RACINE / "backend" / ".env")

from agents.document_audit_agent.llm_commun import CacheMemoire  # noqa: E402
from agents.document_audit_agent.tools import completude_obligations as c01  # noqa: E402

RAPPORT = RACINE / "docs/analyse-explication-document/audit-completude-coffre-fort-sortie.md"
OBLIGATIONS_A_RETIRER = ("durée", "siège social")  # mots cherchés dans la phrase d'obligation

# Mots à chercher dans le texte pour vérifier à la main une obligation jugée ABSENTE.
# Sans cette liste, on retomberait sur les mots longs de la phrase d'obligation.
MOTS_DIAGNOSTIC = (
    ("apport", ("apport",)),
    ("résultat", ("bénéfice", "benefice", "réserve", "reserve", "résultat", "boni", "dividende")),
    ("action", ("actions", "nominative", "catégorie", "categorie")),
)


def mots_de_diagnostic(obligation: str) -> tuple[str, ...]:
    bas = obligation.lower()
    for cle, mots in MOTS_DIAGNOSTIC:
        if cle in bas:
            return mots
    return tuple(m for m in re.findall(r"[a-zéèêàùç]{6,}", bas) if m not in {"statuts", "indiquent"})[:4]


def diagnostiquer(contexte, obligation: str, ecrire) -> None:
    """Pour une obligation jugée ABSENTE : où le texte parle-t-il du sujet ?

    Zéro appel au modèle. Permet de trancher à l'œil entre une vraie omission et
    un faux positif du modèle, sans rouvrir le PDF."""
    mots = mots_de_diagnostic(obligation)
    ecrire(f"       diagnostic — mots cherchés : {', '.join(mots)}")
    trouves = 0
    for bloc in contexte.blocs:
        texte = (bloc.texte or "")
        bas = texte.lower()
        presents = [m for m in mots if m in bas]
        if not presents:
            continue
        trouves += 1
        position = min(bas.find(m) for m in presents)
        extrait = " ".join(texte[max(0, position - 40): position + 110].split())
        ecrire(f"         · {(bloc.code_section or bloc.titre or '?')[:28]:28s} [{', '.join(presents)}] …{extrait}…")
    if not trouves:
        ecrire("         · aucun bloc ne contient ces mots : omission probable (à confirmer dans le PDF)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limite", type=int, default=None, help="nombre maximum de statuts")
    parser.add_argument("--mutation", action="store_true", help="test de détection par retrait d'article")
    parser.add_argument("--blocs-max", type=int, default=None,
                        help="ignorer (sans appel au modèle) les statuts de plus de N blocs : "
                             "ex. 20 pour ne tester que le petit document et économiser le quota")
    parser.add_argument("--cache-base", action="store_true", help="cache des jugements en base (0 jeton au relancement)")
    args = parser.parse_args()

    from backend.entrepreneur.models.document import Document
    from backend.entrepreneur.models.document_version import DocumentVersion
    from backend.entrepreneur.services.document_audit_cache_service import CacheJugementsDB
    from backend.entrepreneur.services.document_audit_context_service import charger_contexte
    from backend.entrepreneur.services.document_audit_llm_service import fabriquer_appel_llm
    from backend.entrepreneur.services.document_instance_service import charger_instance
    from backend.shared.database import SessionLocal

    lignes: list[str] = []

    def ecrire(*morceaux) -> None:
        ligne = " ".join(str(m) for m in morceaux)
        lignes.append(ligne)
        print(ligne, flush=True)

    appel_reel = fabriquer_appel_llm("completude_obligations")
    compteur = {"appels": 0}

    def appel(systeme: str, utilisateur: str) -> str:
        compteur["appels"] += 1
        return appel_reel(systeme, utilisateur)

    db = SessionLocal()
    documents = (
        db.query(Document, DocumentVersion)
        .join(DocumentVersion, Document.current_version_id == DocumentVersion.id)
        .filter(Document.document_type == "statuts")
        .order_by(Document.created_at)
        .all()
    )
    if args.limite:
        documents = documents[: args.limite]
    ecrire(f"C-01 sur {len(documents)} statuts du coffre-fort (modèle réel)")
    ecrire("=" * 100)

    echecs = 0
    premier_contexte = None
    couverture_premier = None
    for document, version in documents:
        nom = version.original_filename or "(sans nom)"
        instance = charger_instance(db, version.id)
        if not instance.analysable:
            ecrire(f"  HORS PERIMETRE  {nom[:40]:40s} {instance.bloquant}")
            continue
        contexte = charger_contexte(db, instance)
        contexte.appel_llm = appel
        contexte.cache_llm = CacheJugementsDB(db) if args.cache_base else CacheMemoire()
        if args.blocs_max and len(contexte.blocs) > args.blocs_max:
            ecrire(f"  IGNORE          {nom[:40]:40s} {len(contexte.blocs)} blocs > --blocs-max {args.blocs_max}")
            continue
        if note := c01.note_perimetre(contexte):
            ecrire(f"  NON VERIFIE     {nom[:40]:40s} {note}")
            echecs += 1
            continue

        debut, avant = time.time(), compteur["appels"]
        try:
            detail = c01.evaluer_couverture_detaillee(contexte)
            couvertes = detail.couvertes
            anomalies = c01.executer(contexte)  # relit le cache : aucun appel en plus pour les lots
        except Exception as exc:  # noqa: BLE001
            ecrire(f"  ECHEC           {nom[:40]:40s} {type(exc).__name__}: {exc}")
            echecs += 1
            continue
        ecrire(
            f"  {nom[:40]:40s} {len(contexte.blocs)} blocs · {len(contexte.obligations)} obligations · "
            f"{compteur['appels'] - avant} appel(s) · {time.time() - debut:.0f}s · "
            f"{len(anomalies)} anomalie(s)"
        )
        manquantes = {a.base_legale: a for a in anomalies}
        for i, o in enumerate(contexte.obligations):
            section = couvertes.get(i)
            etat = f"couverte  ({section})" if i in couvertes else "ABSENTE"
            ecrire(f"       {etat:34s} {o['obligation'][:70]}")
            if i in couvertes:
                ecrire(f"            citation : « {detail.citations[i][:110]} »")
            else:
                for section, citation in detail.refusees.get(i, []):
                    ecrire(f"            REFUSEE : le modèle a dit « couverte » ({section}) mais citation "
                           f"{'absente' if citation is None else 'introuvable : « ' + citation[:90] + ' »'}")
                if i not in detail.refusees:
                    ecrire("            le modèle a répondu « non couverte » dans tous les lots")
                diagnostiquer(contexte, o["obligation"], ecrire)
        for a in anomalies:
            ecrire(f"     -> {a.gravite:9s} {a.confiance:8s} {a.message_court} | {a.base_legale}")
            for manquement in a.incoherences():
                ecrire(f"        !! règle d'anomalie violée : {manquement}")
                echecs += 1
            ecrire(f"        {a.message[:140]}")
            if a.incertitude:
                ecrire(f"        incertitude : {a.incertitude[:140]}")
        ecrire()
        if premier_contexte is None:
            premier_contexte, couverture_premier = contexte, couvertes

    if args.mutation and premier_contexte is not None:
        ecrire("=" * 100)
        ecrire("DETECTION : retrait en mémoire de l'article qui couvre l'obligation")
        for mot in OBLIGATIONS_A_RETIRER:
            indice = next((i for i, o in enumerate(premier_contexte.obligations)
                           if mot in o["obligation"].lower()), None)
            if indice is None or couverture_premier.get(indice) is None:
                ecrire(f"  {mot:14s} N/A (obligation absente de la table ou non couverte au départ)")
                continue
            section = couverture_premier[indice]
            blocs_initiaux = premier_contexte.blocs
            premier_contexte.blocs = [b for b in blocs_initiaux if b.code_section != section]
            premier_contexte.cache_llm = CacheMemoire()  # sinon le cache rejouerait l'ancien jugement
            try:
                apres_detail = c01.evaluer_couverture_detaillee(premier_contexte)
                apres = apres_detail.couvertes
            except Exception as exc:  # noqa: BLE001
                # Limite ou panne du modèle : ce n'est pas un échec de DÉTECTION, et
                # un traceback ferait perdre toute la sortie déjà obtenue (coûteuse).
                ecrire(f"  {mot:14s} NON TESTE : {type(exc).__name__} (modèle indisponible ou limite atteinte)")
                continue
            finally:
                premier_contexte.blocs = blocs_initiaux
            statut = ("DETECTE" if indice not in apres else
                      f"RATE (désormais couverte par {apres[indice]} : « {apres_detail.citations[indice][:90]} »)")
            ecrire(f"  {mot:14s} section « {section} » retirée -> {statut}")
            if indice in apres:
                echecs += 1

    ecrire("=" * 100)
    ecrire(f"BILAN : {compteur['appels']} appel(s) au modèle, {echecs} problème(s)")
    RAPPORT.parent.mkdir(parents=True, exist_ok=True)
    RAPPORT.write_text("```\n" + "\n".join(lignes) + "\n```\n", encoding="utf-8")
    print(f"Sortie écrite : {RAPPORT}")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
