"""Structure RÉELLE des statuts du coffre-fort, et chemin « article › clause » de chaque bloc.

Lancer (aucun appel au modèle de langage, 0 jeton) :
    python agents/document_audit_agent/tests/afficher_structure_coffre_fort.py
    python agents/document_audit_agent/tests/afficher_structure_coffre_fort.py --limite 2
    python agents/document_audit_agent/tests/afficher_structure_coffre_fort.py --phrase "texte à retrouver"

Lit la base et télécharge le PDF, rien d'autre. Sert à vérifier, AVANT de payer une passe du
modèle, que la localisation d'une contradiction dira bien à l'entrepreneur :
  - le titre imprimé de l'article ET celui de la clause (`localisation.chemin_du_bloc`) ;
  - la page où la phrase se trouve (`localisation.page_de_la_phrase`) ;
  - la phrase complète (`localisation.phrase_complete`).

Trois sorties :
1. STRUCTURE : un bloc par ligne (type, page, titre) et son chemin quand il diffère du titre.
2. DIAGNOSTICS : ce qui ferait mentir la règle « le parent d'une clause est le dernier article
   qui la précède » (pages qui reculent, clauses avant tout article, titres non reconnus).
3. PHRASES : chaque phrase est retrouvée dans les blocs et localisée. Par défaut, les phrases
   des contradictions du dernier test réel (spécifiques à CE jeu de statuts : « non retrouvée »
   sur un autre document n'est pas une anomalie). `--phrase` en ajoute.

Sortie brute : docs/analyse-explication-document/structure-coffre-fort-sortie.md
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.chdir(RACINE)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(RACINE / "backend" / ".env")

from agents.document_audit_agent import localisation as loc  # noqa: E402
from agents.document_audit_agent.llm_commun import compacter  # noqa: E402
from agents.shared.document_processing.document_instance.bloc import (  # noqa: E402
    TYPE_ARTICLE,
    TYPE_PREAMBULE,
)

RAPPORT = RACINE / "docs/analyse-explication-document/structure-coffre-fort-sortie.md"
PHRASES_DU_DERNIER_TEST = [
    "La révocation du Président peut être prononcée à tout moment par la collectivité des associés.",
    "La révocation du Président peut être prononcée en cas de justes motifs.",
    "Laquelle somme de 10 £ euros a été régulièrement déposée à un compte ouvert au nom de la Société en formation,",
    "Les apports en numéraire pour un montant total de : 0 euros",
    "Il est divisé en (nombre d'actions non renseigné) actions de 20 000£ euros de valeur nominale chacune",
    "apporte à la Société une somme totale de (somme non renseignée) euros",
]


def page_affichee(bloc) -> str:
    """`page_debut` part de 0 : on affiche comme un lecteur PDF."""
    return "  ?" if bloc.page_debut is None else f"{bloc.page_debut + 1:3d}"


def diagnostics(blocs) -> list[str]:
    """Ce qui rend douteuse la déduction « article parent = dernier article précédent »."""
    problemes = []
    premier_article = next((b.ordre for b in blocs if b.type_bloc == TYPE_ARTICLE), None)
    if premier_article is None:
        problemes.append("AUCUN bloc reconnu comme article (« Article N – … ») : aucun chemin ne peut être donné")
        return problemes
    avant = [b for b in blocs if b.ordre < premier_article and b.type_bloc != TYPE_PREAMBULE]
    for b in avant:
        problemes.append(f"bloc {b.ordre} « {b.titre} » ({b.type_bloc}) précède le premier article : pas de parent")
    pages = [(b.ordre, b.page_debut) for b in blocs if b.page_debut is not None]
    for (o1, p1), (o2, p2) in zip(pages, pages[1:]):
        if p2 < p1:
            problemes.append(f"la page RECULE entre le bloc {o1} (page {p1 + 1}) et le bloc {o2} (page {p2 + 1}) : "
                             "l'ordre des signets n'est peut-être pas l'ordre d'impression")
    sans_page = [b.ordre for b in blocs if b.page_debut is None]
    if sans_page:
        problemes.append(f"blocs sans page connue (titre introuvable dans le PDF) : {sans_page}")
    return problemes


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limite", type=int, default=1, help="nombre de statuts (défaut 1)")
    parser.add_argument("--phrase", action="append", default=[], help="phrase à retrouver (répétable)")
    args = parser.parse_args()

    from backend.entrepreneur.models.document import Document
    from backend.entrepreneur.models.document_version import DocumentVersion
    from backend.entrepreneur.services.document_audit_context_service import charger_contexte
    from backend.entrepreneur.services.document_instance_service import charger_instance
    from backend.shared.database import SessionLocal

    lignes: list[str] = []

    def ecrire(*morceaux) -> None:
        ligne = " ".join(str(m) for m in morceaux)
        lignes.append(ligne)
        print(ligne, flush=True)

    db = SessionLocal()
    documents = (
        db.query(Document, DocumentVersion)
        .join(DocumentVersion, Document.current_version_id == DocumentVersion.id)
        .filter(Document.document_type == "statuts")
        .order_by(Document.created_at)
        .all()
    )[: args.limite]
    ecrire(f"Structure de {len(documents)} statuts du coffre-fort (aucun appel au modèle)")
    phrases = PHRASES_DU_DERNIER_TEST + args.phrase
    problemes_total = 0

    for document, version in documents:
        nom = version.original_filename or "(sans nom)"
        instance = charger_instance(db, version.id)
        ecrire("=" * 100)
        if not instance.analysable:
            ecrire(f"HORS PÉRIMÈTRE {nom[:50]} : {instance.bloquant}")
            continue
        contexte = charger_contexte(db, instance)
        blocs = contexte.blocs
        pages = instance.pages
        ecrire(f"{nom[:60]} — {len(blocs)} blocs, {instance.nb_pages} pages, "
               f"texte par page disponible : {'oui' if len(pages) == instance.nb_pages and pages else 'NON'}")

        ecrire("-" * 100)
        ecrire("STRUCTURE  (ordre, type, page, titre imprimé ; « → » = chemin article › clause)")
        for b in blocs:
            chemin = loc.chemin_du_bloc(blocs, b)
            ecrire(f"  {b.ordre:3d} {b.type_bloc:9s} p{page_affichee(b)}  {b.titre}")
            if chemin != b.titre:
                ecrire(f"{'':27s}→ {chemin}")

        ecrire("-" * 100)
        ecrire("DIAGNOSTICS")
        problemes = diagnostics(blocs)
        problemes_total += len(problemes)
        for p in problemes:
            ecrire(f"  !! {p}")
        if not problemes:
            ecrire("  rien à signaler : l'ordre des signets suit l'ordre des pages, chaque clause a un article avant elle")
        types = {}
        for b in blocs:
            types[b.type_bloc] = types.get(b.type_bloc, 0) + 1
        ecrire(f"  types de blocs : {types}")
        memes = sum(1 for b in blocs if loc.chemin_du_bloc(blocs, b) == b.titre and b.type_bloc != TYPE_ARTICLE
                    and b.type_bloc != TYPE_PREAMBULE)
        ecrire(f"  blocs non-article dont le chemin = leur seul titre (même titre que l'article, ou sans article) : {memes}")

        ecrire("-" * 100)
        ecrire("PHRASES  (chaque phrase retrouvée dans les blocs, puis localisée)")
        for phrase in phrases:
            voulue = compacter(phrase)
            trouves = [b for b in blocs if voulue in compacter(b.texte or "")]
            ecrire(f"  « {phrase[:90]}{'…' if len(phrase) > 90 else ''} »")
            if not trouves:
                ecrire("     non retrouvée dans ce document")
                continue
            for b in trouves:
                e = loc.localiser(blocs, pages, b, phrase)
                ecrire(f"     bloc {b.ordre} ({b.type_bloc}) -> {e.libelle()}")
                ecrire(f"     phrase complète : « {e.phrase} »")
                ecrire(f"     page de la phrase retrouvée dans le texte des pages : {'oui' if e.page_exacte else 'NON (page du titre)'}")

    ecrire("=" * 100)
    ecrire(f"BILAN : {problemes_total} diagnostic(s) à lire ci-dessus (0 appel au modèle, 0 jeton)")
    RAPPORT.parent.mkdir(parents=True, exist_ok=True)
    RAPPORT.write_text("```\n" + "\n".join(lignes) + "\n```\n", encoding="utf-8")
    print(f"Sortie écrite : {RAPPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
