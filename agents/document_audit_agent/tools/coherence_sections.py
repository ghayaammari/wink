"""C-02 — Les sections obligatoires qui n'ont rien à dire.

## La question, et ce qu'on peut vraiment en attendre

*Parmi les sections obligatoires réellement imprimées, lesquelles portent une
donnée jamais renseignée ?*

La réponse naïve serait « celles qui n'ont produit aucune valeur ». Elle est
**fausse par construction**, et la mesure l'a démontré.

## Pourquoi « pas de valeur » ne veut pas dire « vide »

Une `mention_obligatoire` comme `10.4 Adhésion au pacte — engagement
contractuel` a, dans le gabarit, un `texte_statique` **vide**. Son texte, quand
elle en a un, n'est donc pas stocké dans le gabarit : il est produit par le code
du générateur.

Conséquence : une section sans valeur figée peut très bien s'imprimer
normalement. Et comme le découpage de la phase 1 s'arrête aux **ancres** et non
aux sections de contenu, on ne peut pas attribuer une portion de texte à
`10.4` : on sait que l'article 10 est imprimé, pas que `10.4` l'est.

Signaler « section obligatoire vide » sur cette base produirait un faux
signalement sur **les 8 documents pacte** — c'est exactement ce que la première
version de ce contrôle a fait.

## Ce que le contrôle peut donc affirmer, et ce qu'il ne peut pas

| Situation | Verdict possible ? | Sortie |
|---|---|---|
| La section a produit des placeholders, et rien d'autre | **oui** | `section_placeholder` |
| La section a produit des valeurs réelles *et* des placeholders | **oui** | `section_partiellement_renseignee` |
| La section n'a produit aucune valeur | **non** | périmètre, pas anomalie |

La troisième ligne est le cœur de ce fichier. Un contrôle qui ne sait pas doit
le dire au **périmètre**, pas fabriquer une anomalie : « rien à vérifier » et
« quelque chose ne va pas » ne se ressemblent pas, et les confondre fait
perdre à l'utilisateur sa confiance dans tout le rapport.

`note_perimetre()` fournit cette phrase au runner.

## Les deux filtres

### `comportement_section` — est-ce que cette section porte une donnée ?

Mesuré : **40 sections obligatoires sont du `texte_statique`**, du texte figé
qui n'a rien à produire.

| Comportement | C-02 le vérifie |
|---|---|
| `texte_statique` | non — rien à produire |
| `mention_obligatoire` | oui |
| `variante_obligatoire` | oui |
| `donnee_projet` | oui |
| `clause_optionnelle` | non — c'est le choix de l'entrepreneur |

### L'article est-il imprimé ?

Le gabarit compte **29 ancres** de statuts, un PDF réel n'en imprime que **16** :
les articles décochés disparaissent. Une section obligatoire hors document
n'est pas un défaut, c'est un choix. La réponse vient de la jointure des
valeurs — la seule source qui ne dérive pas.
"""
from __future__ import annotations

from agents.document_audit_agent.anomalie import (
    CONFIANCE_HAUTE,
    CIBLE_VALEUR,
    GRAVITE_BLOQUANT,
    GRAVITE_IMPORTANT,
    QUI_ENTREPRENEUR,
    SOURCE_CODE,
    FAMILLE_INT,
    Anomalie,
)
from agents.document_audit_agent.compareurs import est_placeholder
from agents.document_audit_agent.contexte_audit import ContexteAudit

NOM = "coherence_sections"
LIBELLE = "Sections obligatoires renseignées"
CODE_CONTROLE = "C-02"


def executer(contexte: ContexteAudit, precedents: list[Anomalie] | None = None) -> list[Anomalie]:
    precedents = precedents or []
    anomalies: list[Anomalie] = []

    for section in sorted(contexte.sections_a_verifier(), key=lambda s: s.code_section):
        valeurs = contexte.valeurs_de_section(section.code_section)
        if not valeurs:
            # Indécidable — voir la docstring. La phrase qui l'explique est
            # dans le périmètre, via `note_perimetre`.
            continue

        placeholders = [v for v in valeurs if est_placeholder(v.valeur)]
        if not placeholders:
            continue
        reelles = [v for v in valeurs if not est_placeholder(v.valeur)]

        if not reelles:
            anomalies.append(
                Anomalie(
                    code="section_placeholder",
                    message_court="Section obligatoire jamais renseignée",
                    message=(
                        f"« {section.titre} » est une mention obligatoire du document, "
                        f"et aucune de ses {len(placeholders)} valeur(s) n'a été "
                        f"renseignée à la génération : le texte porte "
                        f"« {placeholders[0].valeur} »."
                    ),
                    gravite=GRAVITE_BLOQUANT,
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_INT,
                    cible_type=CIBLE_VALEUR,
                    cible=section.code_section,
                    cible_libelle=section.titre,
                    qui_intervient=QUI_ENTREPRENEUR,
                    source=SOURCE_CODE,
                    confiance=CONFIANCE_HAUTE,
                    notes=[
                        "Variables concernées : "
                        + ", ".join(v.nom_variable for v in placeholders[:6])
                    ],
                )
            )
            continue

        anomalies.append(
            Anomalie(
                code="section_partiellement_renseignee",
                message_court="Section obligatoire partiellement renseignée",
                message=(
                    f"« {section.titre} » a été renseignée pour {len(reelles)} "
                    f"variable(s), mais {len(placeholders)} d'autre(s) n'ont pas été "
                    f"renseignées et portent le texte « {placeholders[0].valeur} »."
                ),
                gravite=GRAVITE_IMPORTANT,
                code_controle=CODE_CONTROLE,
                famille=FAMILLE_INT,
                cible_type=CIBLE_VALEUR,
                cible=section.code_section,
                cible_libelle=section.titre,
                qui_intervient=QUI_ENTREPRENEUR,
                source=SOURCE_CODE,
                confiance=CONFIANCE_HAUTE,
                notes=[
                    "Variables non renseignées : "
                    + ", ".join(v.nom_variable for v in placeholders[:6])
                ],
            )
        )
    return anomalies


def note_perimetre(contexte: ContexteAudit) -> str | None:
    """Ce que ce contrôle n'a PAS pu vérifier, en une phrase.

    Le runner l'ajoute au périmètre. C'est le mécanisme qui applique la règle
    « énumère ce que tu n'as pas pu vérifier » à un contrôle qui, lui, ne peut
    rien en faire d'autre.
    """
    a_verifier = contexte.sections_a_verifier()
    sans_valeur = [
        section
        for section in a_verifier
        if not contexte.valeurs_de_section(section.code_section)
    ]
    if not sans_valeur:
        return None
    return (
        f"{len(sans_valeur)} section(s) obligatoire(s) imprimée(s) n'ont produit "
        f"aucune valeur enregistrée et n'ont donc pas pu être vérifiées : leur "
        f"texte est produit par le générateur, pas par une variable. "
        f"Exemples : " + ", ".join(s.titre for s in sans_valeur[:3])
    )
