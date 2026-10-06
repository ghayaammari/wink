"""Les contrôles de l'audit. Un fichier = un contrôle.

Convention empruntée à `document_generation_validation/tools/`, qui applique
la même règle pour la validation préventive : ajouter une vérification = un
fichier + une ligne dans `CONTROLES_PAR_DOCUMENT`. Rien d'autre à câbler, et
aucun outil ne peut être oublié en silence.

Chaque contrôle expose :

- `NOM` — identifiant technique du contrôle ;
- `LIBELLE` — ce que l'utilisateur voit dans le périmètre du rapport ;
- `CODE_CONTROLE` — `C-01`..`C-12`, pour tracer la dérive d'un contrôle dans
  le temps (un contrôle dont le taux de signalement monte est un contrôle
  dont le prompt est mauvais) ;
- `executer(contexte, precedents) -> list[Anomalie]`.

Un contrôle **ne lève jamais** : s'il échoue, le runner le déclare `non_effectue`
dans le périmètre. Il ne lève pas non plus pour « rien à signaler » : une
absence de résultat n'est pas une anomalie, et un contrôle qui n'a rien trouvé
doit le dire en renvoyant une liste vide, pas en se taisant.
"""
from agents.document_audit_agent.tools import (
    coherence_associes,
    coherence_capital,
    coherence_criteres,
    coherence_dirigeants,
    coherence_identite,
    coherence_sections,
    coherence_valeurs,
    completude_obligations,
)

__all__ = [
    "coherence_associes",
    "coherence_capital",
    "coherence_criteres",
    "coherence_dirigeants",
    "coherence_identite",
    "coherence_sections",
    "coherence_valeurs",
    "completude_obligations",
]
