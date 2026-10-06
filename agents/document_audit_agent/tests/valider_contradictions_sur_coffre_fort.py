"""C-11 (contradictions entre clauses) sur les statuts RÉELS du coffre-fort, avec le VRAI modèle.

Lancer :
    python agents/document_audit_agent/tests/valider_contradictions_sur_coffre_fort.py --limite 1
    python agents/document_audit_agent/tests/valider_contradictions_sur_coffre_fort.py --limite 1 --injection
    python agents/document_audit_agent/tests/valider_contradictions_sur_coffre_fort.py --cache-base

Appelle Groq : 1 appel de détection si le document tient dans le budget, sinon un appel par
couple de lots (voir le PLAN affiché), + au plus `MAX_REPLIS` appels de repli. Le compte
gratuit plafonne à 200 000 jetons PAR JOUR pour l'organisation : commencer par `--limite 1`.
Les jetons RÉELLEMENT consommés (champ `usage` du fournisseur) sont affichés par passe et au bilan.

Trois questions :
1. TAILLE — le plan d'appels (1 appel, ou un appel par couple de lots si le document
   dépasse `MAX_CARACTERES_REQUETE`) est affiché avec la taille de chaque requête réelle
   et une estimation de jetons (≈ 1 jeton pour 3 caractères, mesuré une fois).
2. FAUSSES ALERTES — sur un statuts généré (donc censé être cohérent), que signale le
   modèle ? Chaque contradiction est affichée avec ses citations, la clé de règle choisie
   et ce que le code a décidé (gardée, écartée, refusée faute de preuve).
3. DÉTECTION (`--injection`) — on ajoute EN MÉMOIRE, dans un autre article, une phrase
   BRUTE qui donne une autre durée que celle des statuts (en toutes lettres : les statuts
   écrivent « quatre-vingt-dix-neuf années »), puis on relance : le contrôle doit la signaler.
   Volontairement sans « par dérogation » : une dérogation explicite est une priorité, pas
   une contradiction. Sans ce test, « zéro contradiction » ne prouve pas que le contrôle voit
   quelque chose. Le document en base n'est jamais modifié.

Code de sortie : 0 = tout testé et réussi ; 1 = un problème (injection ratée, règle d'anomalie
violée, échec) ; 2 = rien de raté mais UNE PARTIE N'A PAS ÉTÉ TESTÉE (injection impossible ou
interrompue). Un test qui ne s'exécute pas n'est jamais « réussi ».

`--cache-base` : lit/écrit les réponses dans `cache_jugements_audit` (0 jeton au
relancement). À éviter pour observer la variabilité du modèle. La passe `--injection` utilise
TOUJOURS un cache mémoire neuf : la clé de cache ne dépend pas du texte, elle rejouerait
sinon la réponse de la passe précédente.

Sortie brute : docs/analyse-explication-document/audit-contradictions-coffre-fort-sortie.md
"""
from __future__ import annotations

import argparse
import dataclasses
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

from agents.document_audit_agent.anomalie import _VERDITS_GLOBAUX  # noqa: E402
from agents.document_audit_agent.llm_commun import CacheMemoire, compacter  # noqa: E402
from agents.document_audit_agent.tools import contradictions_clauses as c11  # noqa: E402

RAPPORT = RACINE / "docs/analyse-explication-document/audit-contradictions-coffre-fort-sortie.md"
_DUREE = re.compile(r"dur[ée]e", re.IGNORECASE)
_ANNEES = re.compile(r"\b(ans|ann[ée]es)\b", re.IGNORECASE)
_CINQUANTE = re.compile(r"cinquante|\b50\b", re.IGNORECASE)
CARACTERES_PAR_JETON = 3.0
QUOTA_JOURNALIER = 200_000
"""Jetons par jour de l'offre gratuite Groq (`gpt-oss`), pour l'organisation. Valeur lue
dans la console du fournisseur : à mettre à jour si l'offre change."""


def duree_injectee(texte_de_duree: str) -> str:
    """Une durée, en toutes lettres, différente de celle des statuts : « cinquante ans », ou
    « trente ans » si l'article de durée parle déjà de cinquante. Pas de lecture du nombre
    des statuts (« quatre-vingt-dix-neuf » en lettres) : inutile, il suffit qu'il diffère."""
    return "trente ans" if _CINQUANTE.search(texte_de_duree or "") else "cinquante ans"


def phrase_injectee(duree: str) -> str:
    """Une contradiction BRUTE : une autre durée, sans formule de dérogation."""
    return f" La durée de la société est de {duree} à compter de son immatriculation."


def vise_l_injection(candidat, cible, duree: str) -> bool:
    """Le modèle a-t-il cité la phrase injectée elle-même ? Citer un autre passage du même
    article (une contradiction qui existait déjà) ne prouve pas qu'il l'a vue."""
    return any(b.ordre == cible.ordre and compacter(duree) in compacter(citation)
               for b, citation in candidat.passages)


def bloc_de_duree(blocs):
    """Le bloc qui énonce la durée de la société (deux mots-clés), sinon `None`."""
    return next((b for b in blocs if b.texte and _DUREE.search(b.texte) and _ANNEES.search(b.texte)), None)


def bloc_pour_injection(blocs, bloc_duree):
    """Un autre bloc, le plus éloigné possible dans le document : une contradiction
    entre deux articles distants est le cas que l'appel unique doit tenir."""
    candidats = [b for b in blocs if b.texte and b.texte.strip() and b.ordre != bloc_duree.ordre]
    if not candidats:
        return None
    return max(candidats, key=lambda b: abs(b.ordre - bloc_duree.ordre))


def diagnostiquer_texte(candidat, ecrire) -> None:
    """Pourquoi le texte du modèle est (ou n'est pas) remplacé par le code : montre le
    texte BRUT du modèle et la garde qui s'est déclenchée. Zéro appel au modèle."""
    j = candidat.jugement
    if j is None:
        ecrire("           texte du modèle : INEXPLOITABLE (champ manquant ou valeur inconnue) -> texte neutre")
        return
    mots = len(j.message_court.split())
    verdicts = [m.group(0) for motif in _VERDITS_GLOBAUX for texte in (j.message_court, j.message)
                if (m := motif.search(texte or ""))]
    gardes = []
    if mots > 8:
        gardes.append(f"message_court de {mots} mots (> 8)")
    if verdicts:
        gardes.append(f"verdict global : {verdicts}")
    ecrire(f"           texte du modèle : « {j.message_court} » ({mots} mots) | confiance={j.confiance}")
    ecrire(f"           message brut : {j.message}")
    ecrire(f"           garde : {' ; '.join(gardes) + ' -> remplacé par le texte neutre' if gardes else 'aucune, texte conservé'}")
    insecables = sum((j.message + j.message_court).count(c) for c in ("\u202f", "\u00a0"))
    if insecables:
        ecrire(f"           ({insecables} espace(s) insécable(s) dans le texte du modèle : "
               "peuvent s'afficher collées dans la console Windows)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limite", type=int, default=None, help="nombre maximum de statuts")
    parser.add_argument("--injection", action="store_true", help="test de détection par contradiction injectée")
    parser.add_argument("--blocs-max", type=int, default=None,
                        help="ignorer (sans appel au modèle) les statuts de plus de N blocs")
    parser.add_argument("--cache-base", action="store_true", help="cache en base (0 jeton au relancement)")
    args = parser.parse_args()

    from backend.entrepreneur.models.document import Document
    from backend.entrepreneur.models.document_version import DocumentVersion
    from backend.entrepreneur.services.document_audit_cache_service import CacheJugementsDB
    from backend.entrepreneur.services.document_audit_context_service import charger_contexte
    from backend.entrepreneur.services.document_audit_llm_service import (
        CompteurJetons,
        fabriquer_appel_llm,
    )
    from backend.entrepreneur.services.document_instance_service import charger_instance
    from backend.shared.database import SessionLocal

    lignes: list[str] = []

    def ecrire(*morceaux) -> None:
        ligne = " ".join(str(m) for m in morceaux)
        lignes.append(ligne)
        print(ligne, flush=True)

    jetons = CompteurJetons()
    appel_reel = fabriquer_appel_llm(c11.NOM, jetons)
    compteur = {"appels": 0, "tailles": []}

    def appel(systeme: str, utilisateur: str) -> str:
        compteur["appels"] += 1
        if '"blocs"' in utilisateur[:20]:
            compteur["tailles"].append(len(systeme) + len(utilisateur))
        return appel_reel(systeme, utilisateur)

    def montrer(contexte, titre: str) -> tuple[object, list]:
        """Détection (affichée en détail), puis exécution complète (relit le cache)."""
        debut, avant = time.time(), compteur["appels"]
        entree_avant, sortie_avant = jetons.entree, jetons.sortie
        plan = c11.planifier(contexte)
        if plan is None:
            ecrire("     PLAN : document trop long, aucun découpage ne tient (contrôle non effectué)")
            return None, []
        ecrire(f"     PLAN : {len(plan)} appel(s) de détection, budget {c11.MAX_CARACTERES_REQUETE} caractères")
        for i, groupe in enumerate(plan, 1):
            ecrire(f"       appel {i}: blocs {groupe[0].ordre}..{groupe[-1].ordre} "
                   f"({len(groupe)} blocs, {len(c11.construire_requete(groupe, contexte.regles_conflict))} caractères)")
        tailles_avant = len(compteur["tailles"])
        detection = c11.detecter(contexte)
        for taille in compteur["tailles"][tailles_avant:]:
            ecrire(f"     requête réelle : {taille} caractères (consigne comprise) "
                   f"≈ {int(taille / CARACTERES_PAR_JETON)} jetons")
        ecrire(f"     {titre} : {len(detection.candidats)} contradiction(s) prouvée(s), "
               f"{detection.refuses} refusée(s) faute de preuve")
        for c in detection.candidats:
            ecrire(f"       · règle={c.code_regle!r}"
                   f"{' (écartée : pas une vraie contradiction)' if c.code_regle in c11.REGLES_QUI_ECARTENT else ''}")
            for bloc, citation in c.passages:
                ecrire(f"           {(bloc.titre or bloc.libelle)[:34]:34s} « {citation[:110]} »")
            diagnostiquer_texte(c, ecrire)
        anomalies = c11.executer(contexte)
        ecrire(f"     {compteur['appels'] - avant} appel(s) · {time.time() - debut:.0f}s · "
               f"{len(anomalies)} anomalie(s) rapportée(s)")
        ecrire(f"     jetons mesurés pour cette passe : {jetons.entree - entree_avant} en entrée + "
               f"{jetons.sortie - sortie_avant} en sortie")
        if contexte.details_controles.get(c11.CODE_CONTROLE):
            ecrire(f"     détail du périmètre : {contexte.details_controles[c11.CODE_CONTROLE]}")
        return detection, anomalies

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
    ecrire(f"C-11 sur {len(documents)} statuts du coffre-fort (modèle réel)")
    ecrire("=" * 100)

    echecs = 0
    non_testes = 0
    premier_contexte = None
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
        if note := c11.note_perimetre(contexte):
            ecrire(f"  NON VERIFIE     {nom[:40]:40s} {note}")
            echecs += 1
            continue

        ecrire(f"  {nom[:40]:40s} {len(contexte.blocs)} blocs · {len(contexte.regles_conflict)} règles")
        try:
            _, anomalies = montrer(contexte, "document tel quel")
        except Exception as exc:  # noqa: BLE001
            ecrire(f"  ECHEC           {nom[:40]:40s} {type(exc).__name__}: {exc}")
            echecs += 1
            continue
        for a in anomalies:
            ecrire(f"     -> {a.gravite:9s} {a.confiance:8s} {a.message_court}")
            ecrire(f"        {a.message[:160]}")
            ecrire(f"        règle : {(a.regle_resolution or '(aucune proposition)')[:160]}")
            ecrire(f"        emplacement 1 : {a.cible_libelle}")
            for autre in a.cibles_additionnelles:
                ecrire(f"        emplacement + : {autre['cible_libelle']}")
            for note in a.notes:
                ecrire(f"        note : {note}")
            if a.incertitude:
                ecrire(f"        incertitude : {a.incertitude[:140]}")
            for manquement in a.incoherences():
                ecrire(f"        !! règle d'anomalie violée : {manquement}")
                echecs += 1
        if not anomalies:
            ecrire("     (aucune contradiction signalée : ce n'est pas « aucune contradiction »)")
        ecrire()
        if premier_contexte is None:
            premier_contexte = contexte

    if args.injection and premier_contexte is not None:
        ecrire("=" * 100)
        ecrire("DETECTION : contradiction injectée EN MÉMOIRE (la base n'est pas touchée)")
        blocs_initiaux = premier_contexte.blocs
        duree = bloc_de_duree(blocs_initiaux)
        cible = bloc_pour_injection(blocs_initiaux, duree) if duree else None
        duree_choisie = None
        if duree is None or cible is None:
            ecrire("  NON TESTÉ : aucun article de durée identifiable dans ce document")
            non_testes += 1
        else:
            ecrire(f"  durée lue dans : {duree.titre or duree.libelle}")
            duree_choisie = duree_injectee(duree.texte)
        if duree_choisie is not None:
            injection = phrase_injectee(duree_choisie)
            ecrire(f"  phrase ajoutée dans : {cible.titre or cible.libelle}  « …{injection.strip()}… »")
            modifies = [
                dataclasses.replace(b, texte=(b.texte or "") + injection) if b.ordre == cible.ordre else b
                for b in blocs_initiaux
            ]
            premier_contexte.blocs = modifies
            premier_contexte.cache_llm = CacheMemoire()  # la clé ne dépend pas du texte
            try:
                detection, anomalies = montrer(premier_contexte, "document modifié")
                if detection is None:
                    raise RuntimeError("document trop long : détection impossible")
                vu = any(vise_l_injection(c, cible, duree_choisie) for c in detection.candidats)
                rapportee = any(vise_l_injection(c, cible, duree_choisie)
                                and c.code_regle not in c11.REGLES_QUI_ECARTENT
                                for c in detection.candidats)
                if not vu:
                    ecrire("  RESULTAT : RATE (le modèle n'a pas relié la phrase injectée au reste)")
                    echecs += 1
                elif not rapportee:
                    ecrire("  RESULTAT : VU MAIS ECARTE (règle complementaire/silence : l'utilisateur ne la verrait pas)")
                    echecs += 1
                else:
                    ecrire("  RESULTAT : DETECTE et rapportée")
                for a in anomalies:
                    ecrire(f"     -> {a.gravite:9s} {a.confiance:8s} {a.message_court} | {(a.regle_resolution or '')[:90]}")
                    for note in a.notes:
                        ecrire(f"        note : {note}")
                    for manquement in a.incoherences():
                        ecrire(f"        !! règle d'anomalie violée : {manquement}")
                        echecs += 1
            except Exception as exc:  # noqa: BLE001
                # Limite ou panne du modèle : pas un échec de DÉTECTION, et un traceback
                # ferait perdre la sortie déjà obtenue (coûteuse).
                ecrire(f"  NON TESTÉ : {type(exc).__name__} (modèle indisponible ou limite atteinte) {exc}")
                non_testes += 1
            finally:
                premier_contexte.blocs = blocs_initiaux
    elif args.injection:
        ecrire("=" * 100)
        ecrire("DETECTION : NON TESTÉ : aucun statuts exploitable n'a pu servir de base à l'injection")
        non_testes += 1

    ecrire("=" * 100)
    ecrire(f"BILAN : {compteur['appels']} appel(s) au modèle, {echecs} problème(s), "
           f"{non_testes} partie(s) NON TESTÉE(S) (ni réussies ni ratées)")
    if args.injection and non_testes:
        ecrire("  => le test de détection n'a PAS été fait : « 0 problème » ne le valide pas.")
    estimation = int(sum(compteur["tailles"]) / CARACTERES_PAR_JETON)
    ecrire(f"JETONS MESURÉS : {jetons.entree} en entrée + {jetons.sortie} en sortie = {jetons.total} "
           f"({100 * jetons.total / QUOTA_JOURNALIER:.0f} % du quota journalier de {QUOTA_JOURNALIER})")
    ecrire(f"  estimation des seules requêtes de détection : ≈ {estimation} jetons "
           f"(à comparer à l'entrée mesurée, replis compris)")
    if jetons.sans_mesure:
        ecrire(f"  ATTENTION : {jetons.sans_mesure} appel(s) sans mesure fournie : le total est un minimum")
    RAPPORT.parent.mkdir(parents=True, exist_ok=True)
    RAPPORT.write_text("```\n" + "\n".join(lignes) + "\n```\n", encoding="utf-8")
    print(f"Sortie écrite : {RAPPORT}")
    return 1 if echecs else (2 if non_testes else 0)


if __name__ == "__main__":
    sys.exit(main())
