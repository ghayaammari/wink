"""Service 1.1.17 — formulation des anomalies pour l'utilisateur (écran et PDF).

Une seule responsabilité : les phrases lisibles qui entourent une anomalie. Elles sont construites
ICI, à partir de données déjà certaines (famille, code du contrôle, base légale, source), et non
redemandées au modèle : sa formulation varie d'un audit à l'autre, la nôtre non. L'écran et le PDF
reçoivent les mêmes phrases par l'API, il n'y a donc qu'une copie à maintenir.

Aucune phrase ne dit « conforme » ou « non conforme » : le rapport informe, il ne tranche pas.
"""
from __future__ import annotations

LIBELLE_SANS_CIBLE = "Ensemble du document"
# Une obligation légale absente n'a pas d'endroit où la pointer : on le dit en termes simples.
LIBELLE_SANS_CIBLE_PAR_FAMILLE = {"LEG": "Mentions non retrouvées"}

# Par contrôle d'abord (C-01 : seule anomalie LEG ; C-11 : contradiction entre clauses), puis par
# famille pour OBS (même geste quel que soit le champ). Un contrôle INT sans ligne ici n'a pas de
# « que faire » : volontairement vide plutôt qu'une consigne qui ne s'appliquerait pas.
_QUE_FAIRE = {
    "C-01": (
        "Vérifiez si cette information figure dans votre document. "
        "Si ce n'est pas le cas, elle est à ajouter."
    ),
    "C-11": (
        "Relisez ensemble les passages concernés et harmonisez-les. "
        "Il peut s'agir d'une simple faute de frappe."
    ),
}
_QUE_FAIRE_FAMILLE = {
    "OBS": "Vérifiez lequel est juste, votre profil ou le document. Les deux doivent dire la même chose.",
}

# Limites d'un contrôle, en langage simple. Les `detail` du périmètre sont écrits pour les
# développeurs (« instantané figé », « un seul appel au modèle ») : ils restent dans le PDF
# technique et les logs, pas sur l'écran. Un contrôle sans ligne ici reçoit la phrase générique.
_LIMITES_PAR_CONTROLE = {
    "C-02": (
        "Certaines sections n'ont pas pu être comparées à votre projet : leur texte est produit "
        "automatiquement par Wink, sans valeur saisie à comparer."
    ),
    "C-08": (
        "Les renvois et les critères de validité ne sont pas contrôlés : ils dépendent de décisions "
        "juridiques que l'analyse ne peut pas trancher."
    ),
    "C-11": (
        "Document long : une contradiction entre trois clauses éloignées peut échapper à l'analyse. "
        "Les clauses sont comparées deux à deux."
    ),
}
_LIMITE_NON_EFFECTUE = "Cette vérification n'a pas pu être faite."
_LIMITE_BLOCS = (
    "Certaines parties du document n'ont pas pu être localisées dans le PDF : "
    "elles n'ont pas été vérifiées."
)
_LIMITE_GENERIQUE = "Cette vérification n'a été menée que partiellement."

_A_CONFIRMER = "Détecté par une analyse automatique : à confirmer par vous."


def libelle_sans_cible(famille: str) -> str:
    return LIBELLE_SANS_CIBLE_PAR_FAMILLE.get(famille, LIBELLE_SANS_CIBLE)


def pourquoi_demande(famille: str, base_legale: str | None) -> str | None:
    """LEG seulement, et seulement si la base légale est connue : jamais une référence inventée."""
    if famille != "LEG" or not base_legale:
        return None
    return f"La loi demande de prévoir cette mention ({base_legale})."


def que_faire(famille: str, code_controle: str) -> str | None:
    return _QUE_FAIRE.get(code_controle) or _QUE_FAIRE_FAMILLE.get(famille)


def limite_perimetre(
    code_controle: str, statut: str, detail: str | None, blocs_non_verifies: list[str] | None
) -> str | None:
    """Ce qu'un contrôle n'a PAS couvert, en une phrase, ou `None` s'il a tout couvert.

    Une limite existe dès que le contrôle n'a pas tourné, a des parties non vérifiées, ou a écrit
    un `detail` (c'est ainsi que les contrôles signalent une couverture partielle). Jamais `None`
    dans ces cas : ce serait un faux silence."""
    if statut == "non_effectue":
        return _LIMITE_NON_EFFECTUE
    if blocs_non_verifies:
        return _LIMITE_BLOCS
    if detail:
        return _LIMITES_PAR_CONTROLE.get(code_controle, _LIMITE_GENERIQUE)
    return None


def message_pause(en_pause_jusqua, maintenant, statut_rapport: str) -> str | None:
    """La phrase quand l'analyse attend un quota. `None` si pas de pause, si elle est finie, ou si
    le rapport est clos (une pause périmée ne doit pas rester affichée sur un rapport terminé)."""
    if en_pause_jusqua is None or statut_rapport != "en_cours":
        return None
    secondes = (en_pause_jusqua - maintenant).total_seconds()
    if secondes <= 0:
        return None
    if secondes <= 75:
        reprise = "dans environ 1 minute"
    else:
        reprise = f"dans environ {int(-(-secondes // 60))} minutes"
    return (
        "Notre service d'analyse est très sollicité. "
        f"L'analyse reprend toute seule {reprise}. Vous n'avez rien à faire."
    )


def a_confirmer(source: str) -> str | None:
    """Un constat du modèle est un jugement, pas un calcul : on le dit avant de laisser le lecteur
    s'y fier. Les vérifications par le code, exactes, n'ont pas cette réserve."""
    return _A_CONFIRMER if source in ("llm", "les_deux") else None


def preuves(blocs: list[dict], notes: list[str] | None) -> tuple[list[dict], list[str]] | None:
    """INT-3 : les passages en conflit, chacun avec sa citation. `blocs` = le bloc principal puis les
    blocs additionnels (`libelle`, `cible`, `cible_type`, `est_ouvrable`). `None` s'il n'y a qu'un bloc.

    Chaque note du contrôle se termine par « — {libellé du bloc} » : la citation est rattachée à son
    bloc par ce suffixe. Une note qui ne se rattache à aucun bloc n'est jamais perdue : elle est
    rendue telle quelle dans le second élément. Calculé ici, une fois, pour l'écran et le PDF."""
    if len(blocs) < 2:
        return None
    restantes = list(notes or [])
    resultat = []
    for bloc in blocs:
        suffixe = f" — {bloc['libelle']}"
        citation = None
        for i, note in enumerate(restantes):
            if note.endswith(suffixe):
                citation = note[: -len(suffixe)]
                del restantes[i]
                break
        resultat.append({**bloc, "citation": citation})
    return resultat, restantes
