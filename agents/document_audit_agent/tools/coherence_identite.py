"""C-04 — L'identité de la société : dénomination, siège, forme, SIREN.

## Ce que le contrôle compare

Quatre grandeurs, quatre variables figées, quatre colonnes du profil :

| Élément | Variable figée | Colonne profil |
|---|---|---|
| Dénomination | `denomination_sociale` | `legal_name` |
| Siège | `siege_social` | `registered_address` (JSONB) |
| Forme juridique | `type_societe` | `legal_form` |
| SIREN | `numero_siren` | `siren` |

## Le principe, identique à C-03

La valeur figée est le pivot. On compare :

1. **profil ↔ valeur figée** — la donnée a-t-elle changé depuis la génération ?
2. **valeur figée ↔ texte imprimé** — le document dit-il ce qu'il a enregistré ?

Et une troisième, qu'il ne faut pas oublier :

3. **la donnée est-elle lisible des deux côtés ?** — sinon on le dit, on ne
   compare pas à l'aveugle.

## Ce qui n'est pas une divergence

Trois cas, tous traités explicitement parce qu'un faux signalement ici serait
plus coûteux qu'une absence de signalement :

- **« SAS » contre « par actions simplifiée »** — la même forme écrite
  autrement. Une table de synonymes le reconnaît ; hors table, le résultat est
  `non comparable`, **pas** « divergent ».
- **L'adresse** — le profil la stocke en JSONB, le document l'imprime à plat.
  Comparer caractère par caractère donnerait toujours « différent ».
- **Le placeholder** — `(siège social non renseigné)` n'est pas une valeur
  difficile à lire, c'est une donnée **jamais saisie**. Gravité bloquante :
  des statuts sans siège ni dénomination ne sont pas déposables.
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
    FAMILLE_OBS,
    Anomalie,
)
from agents.document_audit_agent.compareurs import (
    comparer_adresse,
    comparer_chiffres,
    comparer_forme_juridique,
    comparer_texte,
    est_placeholder,
)
from agents.document_audit_agent.contexte_audit import ContexteAudit

NOM = "coherence_identite"
LIBELLE = "Identité de la société"
CODE_CONTROLE = "C-04"

# (code du contrôle interne, nom de variable figée, attribut du profil)
CHAMPS = (
    ("denomination", "denomination_sociale", "legal_name"),
    ("siege", "siege_social", "registered_address"),
    ("forme_juridique", "type_societe", "legal_form"),
    ("siren", "numero_siren", "siren"),
)

# La forme juridique a sa propre comparaison (table de synonymes) ; le siege a la
# sienne (le profil le stocke en JSONB, le document l'imprime a plat) ; le SIREN
# sur ses seuls chiffres (`123 456 789` et `123456789` sont le meme numero).
COMPAREURS = {
    "denomination": comparer_texte,
    "siege": comparer_adresse,
    "forme_juridique": comparer_forme_juridique,
    "siren": comparer_chiffres,
}


def executer(contexte: ContexteAudit, precedents: list[Anomalie] | None = None) -> list[Anomalie]:
    precedents = precedents or []
    anomalies: list[Anomalie] = []
    non_comparables: list[str] = []

    for bloc in contexte.blocs:
        for cle, variable, attribut_profil in CHAMPS:
            figee = bloc.valeur(variable)
            if figee is None:
                continue
            valeur_profil = getattr(contexte.profil, attribut_profil, None)
            libelle = bloc.titre

            # --- le projet n'a rien a opposer ----------------------------
            # Une valeur absente du PROFIL n'est pas « non comparable » : il n'y
            # a rien a comparer. Le signaler produirait un rapport d'ecretage
            # sur chaque dossier dont le projet est incomplet -- et l'utilisateur
            # cesserait de lire. C'est le perimetre du rapport qui porte
            # l'information, via le runner.
            if valeur_profil is None or not str(valeur_profil).strip():
                continue

            # --- la donnee n'a jamais ete saisie -------------------------
            if est_placeholder(figee.valeur):
                anomalies.append(
                    Anomalie(
                        code=f"identite_{cle}_non_renseignee",
                        message_court=f"{_libelle(cle)} jamais renseignée",
                        message=(
                            f"Le document a été généré sans {libelle_champ(cle)} : "
                            f"à la place de la valeur, le texte porte « {figee.valeur} »."
                        ),
                        gravite=GRAVITE_BLOQUANT,
                        code_controle=CODE_CONTROLE,
                        famille=FAMILLE_INT,
                        cible_type=CIBLE_VALEUR,
                        cible=figee.code_section,
                        cible_libelle=libelle,
                        champ=figee.nom_variable,
                        valeur_actuelle=str(figee.valeur),
                        qui_intervient=QUI_ENTREPRENEUR,
                        source=SOURCE_CODE,
                        confiance=CONFIANCE_HAUTE,
                        notes=[f"Les {libelle_champ(cle)} sont une mention obligatoire du dépôt."],
                    )
                )
                continue

            comparer = COMPAREURS[cle]
            resultat = comparer(valeur_profil, figee.valeur)

            if resultat.non_comparable:
                non_comparables.append(
                    f"{libelle_champ(cle)} : profil {valeur_profil!r} / document {figee.valeur!r}"
                    + (f" ({resultat.motif})" if resultat.motif else "")
                )
                continue

            if resultat.different:
                anomalies.append(
                    Anomalie(
                        code=f"identite_{cle}_divergente",
                        message_court=f"{_libelle(cle)} différente du profil",
                        message=(
                            f"Le document porte {libelle_champ(cle)} « {figee.valeur} », "
                            f"votre profil indique « {valeur_profil} »."
                        ),
                        gravite=GRAVITE_IMPORTANT,
                        code_controle=CODE_CONTROLE,
                        famille=FAMILLE_OBS,
                        cible_type=CIBLE_VALEUR,
                        cible=figee.code_section,
                        cible_libelle=libelle,
                        champ=figee.nom_variable,
                        valeur_actuelle=str(figee.valeur),
                        qui_intervient=QUI_ENTREPRENEUR,
                        source=SOURCE_CODE,
                        confiance=CONFIANCE_HAUTE,
                        notes=[resultat.motif] if resultat.motif else [],
                    )
                )

    # --- ce qui n'a pas pu etre compare, et c'est dit -----------------
    if non_comparables:
        anomalies.append(
            Anomalie(
                code="identite_non_comparable",
                message_court="Identité non comparable au profil",
                message=(
                    f"{len(non_comparables)} élément(s) d'identité n'ont pas pu être "
                    f"comparés au profil, faute d'écriture commune."
                ),
                gravite=GRAVITE_IMPORTANT,
                code_controle=CODE_CONTROLE,
                famille=FAMILLE_OBS,
                cible_type="document",
                source=SOURCE_CODE,
                confiance=CONFIANCE_HAUTE,
                incertitude=" ; ".join(non_comparables[:5]),
                notes=[
                    "Non comparable ne veut pas dire divergent : le contrôle refuse de "
                    "conclure sur une écriture qu'il ne sait pas rapprocher.",
                ],
            )
        )
    return anomalies


LIBELLES = {
    "denomination": ("dénomination sociale", "la dénomination sociale"),
    "siege": ("siège social", "le siège social"),
    "forme_juridique": ("forme juridique", "la forme juridique"),
    "siren": ("SIREN", "le numéro SIREN"),
}


def _libelle(cle: str) -> str:
    return LIBELLES[cle][0].capitalize()


def libelle_champ(cle: str) -> str:
    return LIBELLES[cle][1]
