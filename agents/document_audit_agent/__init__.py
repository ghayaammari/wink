"""Agent d'audit des documents générés (service 1.1.17, phase 0).

Deux agents distincts, deux dossiers distincts, zéro sous-agent hiérarchique :

- `agents/document_audit_agent/` (ici) — **l'audit**. Un job, pas une
  conversation. Produit un rapport structuré, persisté, cliquable.
- `agents/document_explanation_agent/` — **l'explication**. Conversationnelle,
  parcours guidé avec un curseur.

Ils sont séparés parce que leurs contrats sont opposés. `ContractAgent` lit le
**modèle type** des clauses, renvoie du texte libre, et retire les codes
techniques avant de répondre ; un audit doit savoir quelles clauses sont dans
**ce** document, exposer les codes pour que le frontend vise la clause, et
rendre un rapport. Ajouter un `mode="audit"` à `ContractAgent` aurait produit
une classe avec deux contrats contradictoires.

## Le contrat de données d'abord

`anomalie.py` et `rapport.py` définissent ce que l'audit produit, avant tout
contrôle. Sans cela on écrit huit contrôles qui ne se parlent pas. Les trois
points à ne pas défaire :

1. **Aucun verdict.** Le rapport énumère (`perimetre`), il ne conclut pas. Un
   verdict non vérifiable par l'utilisateur le pousse à cesser de chercher.
2. **`source` et `confiance` visibles par défaut.** C'est la contrepartie de
   l'absence de juriste : un contrôle déterministe est une garantie, un contrôle
   LLM est une hypothèse.
3. **Aucune correction appliquée automatiquement.** `valeur_a_appliquer` n'est
   renseignée que si la valeur est *calculée* par le code. Le LLM propose,
   l'humain applique, et c'est un **nouveau** document qui est généré.

## Importé de la phase 1

`InstanceDocument` (`agents/shared/document_processing/document_instance/`) est
le document découpé et rattaché au gabarit. C'est l'entrée des contrôles : sans
`code_section` sur un bloc, une anomalie ne peut pas être ramenée à son écran de
rédaction.
"""
from agents.document_audit_agent.anomalie import (
    CONFIANCES,
    GRAVITE_BLOQUANT,
    GRAVITE_IMPORTANT,
    GRAVITE_MINEUR,
    GRAVITES,
    FAMILLES,
    FAMILLE_INT,
    FAMILLE_LEG,
    FAMILLE_OBS,
    MOTS_DE_VERDICT,
    SOURCES,
    SOURCE_CODE,
    SOURCE_LLM,
    SOURCE_LLM_ET_CODE,
    STATUTS,
    STATUT_CORRIGEE,
    STATUT_IGNOREE,
    STATUT_OUVERT,
    STATUT_SIGNALEE,
    Anomalie,
    depuis_probleme,
)
from agents.document_audit_agent.rapport import (
    PERIMETRE_AVEC_ANOMALIES,
    PERIMETRE_EFFECTUE,
    PERIMETRE_NON_EFFECTUE,
    PERIMETRE_SANS_ANOMALIE,
    RAPPORT_ECHEC,
    RAPPORT_EN_COURS,
    RAPPORT_PARTIEL,
    RAPPORT_STATUTS,
    RAPPORT_TERMINE,
    Perimetre,
    RapportAudit,
)

__all__ = [
    "CONFIANCES",
    "GRAVITES",
    "GRAVITE_BLOQUANT",
    "GRAVITE_IMPORTANT",
    "GRAVITE_MINEUR",
    "MOTS_DE_VERDICT",
    "PERIMETRE_AVEC_ANOMALIES",
    "PERIMETRE_EFFECTUE",
    "PERIMETRE_NON_EFFECTUE",
    "PERIMETRE_SANS_ANOMALIE",
    "RAPPORT_ECHEC",
    "RAPPORT_EN_COURS",
    "RAPPORT_PARTIEL",
    "RAPPORT_STATUTS",
    "RAPPORT_TERMINE",
    "SOURCES",
    "SOURCE_CODE",
    "SOURCE_LLM",
    "SOURCE_LLM_ET_CODE",
    "STATUTS",
    "STATUT_CORRIGEE",
    "STATUT_IGNOREE",
    "STATUT_OUVERT",
    "STATUT_SIGNALEE",
    "Anomalie",
    "Perimetre",
    "RapportAudit",
    "depuis_probleme",
    "FAMILLES",
    "FAMILLE_INT",
    "FAMILLE_LEG",
    "FAMILLE_OBS",
]
