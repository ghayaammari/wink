"""Compare deux fichiers d'obligations (manuel / LLM) — service 1.1.17, C-01.

    python -m backend.shared.knowledge_base.scripts.statuts_sas.compare_obligations

Écrit `docs/analyse-explication-document/comparaison-obligations.md`. Ne dit pas
« lequel est mieux » : il montre ce qui est commun, ce qui n'existe que d'un
côté, et les écarts de sources. Le jugement revient à l'humain, parce que « une
obligation en plus » peut être un oubli du manuel comme une invention du LLM.

Appariement : deux obligations vont ensemble si leurs sources (articles) et leurs
mots se ressemblent (score ≥ 0,5 ET au moins 20 % de mots communs, 1 pour 1, les
meilleurs scores d'abord). Le seuil sur les mots évite d'apparier deux obligations
qui partagent seulement leur article (ex. « apports » et « établis par écrit »).
"""
import json
import re
from pathlib import Path

DONNEES = Path(__file__).resolve().parents[1] / "data" / "statuts_sas"
MANUEL = DONNEES / "obligations_documentaire_manuel.json"
LLM = DONNEES / "obligations_documentaire_llm.json"
RAPPORT = Path(__file__).resolve().parents[5] / "docs" / "analyse-explication-document" / "comparaison-obligations.md"

SEUIL = 0.5
SEUIL_MOTS = 0.2  # un article en commun ne suffit pas : 1835 fonde plusieurs obligations distinctes
_MOTS_VIDES = {"les", "des", "de", "la", "le", "du", "et", "ou", "en", "un", "une", "au", "aux", "qui", "que",
               "statuts", "societe", "dans", "par", "sur", "pour", "est", "sont", "leur", "leurs", "son", "ses"}


def _mots(texte: str) -> set[str]:
    texte = texte.lower().replace("é", "e").replace("è", "e").replace("ê", "e").replace("à", "a").replace("ç", "c")
    return {m for m in re.findall(r"[a-z]{3,}", texte) if m not in _MOTS_VIDES}


def _articles(obligation: dict) -> set[str]:
    return {f"{s['code_source']} {s['article_numero']}" for s in obligation["sources"]}


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def score(a: dict, b: dict) -> float:
    return 0.5 * _jaccard(_articles(a), _articles(b)) + 0.5 * _jaccard(_mots(a["obligation"]), _mots(b["obligation"]))


def apparier(manuel: list[dict], llm: list[dict]) -> tuple[list[tuple[int, int, float]], list[int], list[int]]:
    """(paires (i_manuel, j_llm, score), manuel seul, llm seul)."""
    candidats = sorted(
        (
            (score(m, l), i, j)
            for i, m in enumerate(manuel)
            for j, l in enumerate(llm)
            if _jaccard(_mots(m["obligation"]), _mots(l["obligation"])) >= SEUIL_MOTS
        ),
        reverse=True,
    )
    paires, pris_m, pris_l = [], set(), set()
    for s, i, j in candidats:
        if s < SEUIL:
            break
        if i in pris_m or j in pris_l:
            continue
        paires.append((i, j, s))
        pris_m.add(i)
        pris_l.add(j)
    return (
        sorted(paires),
        [i for i in range(len(manuel)) if i not in pris_m],
        [j for j in range(len(llm)) if j not in pris_l],
    )


def _ligne(o: dict) -> str:
    return f"{o['obligation']}  _(sources : {', '.join(sorted(_articles(o)))})_"


def rediger(manuel: dict, llm: dict) -> str:
    m, l = manuel["obligations"], llm["obligations"]
    paires, seul_m, seul_l = apparier(m, l)
    sortie = [
        "# Comparaison des obligations : manuel vs LLM",
        "",
        f"- Manuel : {len(m)} obligations",
        f"- LLM ({llm.get('modele', '?')}) : {len(l)} obligations, "
        f"{len(llm.get('ecartees', []))} écartées, {len(llm.get('rejetees', []))} rejetées (extrait introuvable)",
        f"- Appariées : {len(paires)} · seulement manuel : {len(seul_m)} · seulement LLM : {len(seul_l)}",
        "",
        "## Appariées",
        "",
    ]
    for i, j, s in paires:
        ecart = _articles(m[i]) ^ _articles(l[j])
        sortie.append(f"- (score {s:.2f}) **Manuel** : {m[i]['obligation']}")
        sortie.append(f"  **LLM** : {l[j]['obligation']}")
        if ecart:
            sortie.append(f"  ⚠ sources différentes : {', '.join(sorted(ecart))}")
    sortie += ["", "## Seulement dans le manuel", ""]
    sortie += [f"- {_ligne(m[i])}" for i in seul_m] or ["- (aucune)"]
    sortie += ["", "## Seulement dans le LLM", ""]
    sortie += [f"- {_ligne(l[j])}" for j in seul_l] or ["- (aucune)"]
    sortie += ["", "## Écartées par le LLM (conditionnelles / facultatives)", ""]
    sortie += [f"- [{e['article']}] ({e['nature']}) {e['obligation']}" for e in llm.get("ecartees", [])] or ["- (aucune)"]
    sortie += ["", "## Rejetées par le LLM (extrait absent de l'article)", ""]
    sortie += [f"- [{e['article']}] {e['obligation']} — « {e['extrait']} »" for e in llm.get("rejetees", [])] or ["- (aucune)"]
    return "\n".join(sortie) + "\n"


def main() -> None:
    manuel = json.loads(MANUEL.read_text(encoding="utf-8"))
    llm = json.loads(LLM.read_text(encoding="utf-8"))
    RAPPORT.parent.mkdir(parents=True, exist_ok=True)
    RAPPORT.write_text(rediger(manuel, llm), encoding="utf-8")
    print(f"Écrit : {RAPPORT}")


if __name__ == "__main__":
    main()
