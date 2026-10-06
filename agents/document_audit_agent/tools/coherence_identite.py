"""C-04 — Le document figé et le profil vivant : les champs de `project_legal_profiles`.

## Ce que le contrôle compare

Treize champs du profil, chacun lu dans la variable figée que le document a
enregistrée. Table complète : `CHAMPS` ci-dessous, vérifiée dans le code du
générateur (`auto_profil_juridique`).

Les noms de variable **diffèrent entre les deux documents** : le capital est
`capital_social` dans les statuts et `capital` dans le pacte. Plusieurs champs
n'existent que dans les statuts (`duree_societe`, `sigle`, `raison_d_etre`,
`objectifs_ess`, `rcs`) : pour le pacte ils n'ont pas de variable, donc **ne sont
pas contrôlés** — absence de variable ne veut pas dire « manquant ».

## Le principe

La valeur figée est le pivot. On compare :

1. **profil ↔ valeur figée** — la donnée a-t-elle changé depuis la génération ?
   (famille OBS)
2. **la donnée a-t-elle été saisie ?** — un placeholder jamais rempli
   (famille INT).
3. **la donnée est-elle lisible des deux côtés ?** — sinon on le dit, on ne
   compare pas à l'aveugle (`identite_non_comparable`).

La comparaison **valeur figée ↔ texte imprimé** du capital reste dans
`coherence_capital.py` (C-03), qui garde aussi `capital_non_renseigne`.

## Un comparateur par type de donnée, pas une égalité unique

Texte, forme juridique (table de synonymes), adresse (JSONB contre texte à
plat), numéro (chiffres seuls), nombre (avec ou sans tolérance). Un seul
comparateur appliqué à tout produirait des faux signalements — `SAS` contre
« société par actions simplifiée », ou `20000.00` contre `20 000`.

## La tolérance d'un centime

Réservée aux **montants lus dans le texte** (`capital_social`,
`valeur_nominale`) : l'arrondi de lecture du PDF produit un centime qui n'est pas
un changement. Un entier (`nombre_actions`, `duree_societe`) reste strict : pour
lui, un écart de 1 est un vrai écart.

## Ce qui n'est pas une divergence

- **« SAS » contre « par actions simplifiée »** — hors table de synonymes, le
  résultat est `non comparable`, **pas** « divergent ».
- **L'adresse** — le profil la stocke en JSONB, le document l'imprime à plat.
- **Le placeholder** — `(siège social non renseigné)` n'est pas une valeur
  difficile à lire, c'est une donnée **jamais saisie**.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from functools import partial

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
    adresse_en_texte,
    comparer_adresse,
    comparer_chiffres,
    comparer_forme_juridique,
    comparer_nombre,
    comparer_texte,
    est_placeholder,
)
from agents.document_audit_agent.contexte_audit import ContexteAudit

NOM = "coherence_identite"
LIBELLE = "Données du profil juridique"
CODE_CONTROLE = "C-04"

# Un montant lu dans le texte : un centime d'écart est du bruit de lecture.
_COMPARER_MONTANT = partial(comparer_nombre, tolerance=Decimal("0.01"))

STATUTS = "statuts"
PACTE = "pacte_fondateurs"


@dataclass(frozen=True)
class ChampProfil:
    """Un champ du profil, et comment le retrouver dans chaque document."""

    cle: str
    """Fait partie du code d'anomalie : `identite_{cle}_divergente`."""
    attribut: str
    """Attribut de `ProfilEntrepreneur`."""
    variables: dict[str, tuple[str, ...]]
    """Nom(s) de la variable figée, par type de document. Un type absent de ce
    dictionnaire n'imprime pas ce champ : il n'est pas contrôlé."""
    comparateur: Callable
    libelle: str
    avec_article: str
    accord: str = ""
    """Accord de « différent » / « renseigné » : `""`, `"e"`, `"s"` ou `"es"`."""
    suffixe: bool = False
    """Accepte `nom#N` (variable répétée par associé)."""
    obligatoire_depot: bool = False
    """Mention obligatoire du dépôt : un placeholder est alors bloquant."""
    placeholder_ailleurs: bool = False
    """Le placeholder est signalé par un autre contrôle (C-03 pour le capital) :
    le signaler ici doublerait l'anomalie."""


CHAMPS: tuple[ChampProfil, ...] = (
    ChampProfil("denomination", "legal_name", {STATUTS: ("denomination_sociale",), PACTE: ("denomination_sociale",)},
                comparer_texte, "dénomination sociale", "la dénomination sociale", "e", obligatoire_depot=True),
    ChampProfil("siege", "registered_address", {STATUTS: ("siege_social",), PACTE: ("siege_social",)},
                comparer_adresse, "siège social", "le siège social", obligatoire_depot=True),
    ChampProfil("forme_juridique", "legal_form", {STATUTS: ("type_societe",), PACTE: ("type_societe",)},
                comparer_forme_juridique, "forme juridique", "la forme juridique", "e", obligatoire_depot=True),
    ChampProfil("siren", "siren", {STATUTS: ("numero_siren",), PACTE: ("numero_siren",)},
                comparer_chiffres, "SIREN", "le numéro SIREN", obligatoire_depot=True),
    # `total_capital` est un calcul : il ne sert que de repli dans les statuts.
    ChampProfil("capital", "capital_social", {STATUTS: ("capital_social", "total_capital"), PACTE: ("capital",)},
                _COMPARER_MONTANT, "capital social", "le capital social", suffixe=True, placeholder_ailleurs=True),
    ChampProfil("objet_social", "objet_social", {STATUTS: ("activites_societe",), PACTE: ("activites_societe",)},
                comparer_texte, "objet social", "l'objet social"),
    ChampProfil("valeur_nominale", "valeur_nominale", {STATUTS: ("valeur_nominale",), PACTE: ("valeur_nominale",)},
                _COMPARER_MONTANT, "valeur nominale", "la valeur nominale", "e", suffixe=True),
    # Total de l'Article 6 (statuts) / préambule (pacte), PAS `nombre_actions#N`
    # qui est le calcul propre à chaque associé : correspondance exacte.
    ChampProfil("nombre_actions", "nombre_actions", {STATUTS: ("nombre_actions",), PACTE: ("nombre_actions",)},
                comparer_nombre, "nombre d'actions", "le nombre d'actions"),
    # --- statuts uniquement : le pacte n'imprime pas ces champs ------------
    ChampProfil("duree", "duree_societe", {STATUTS: ("duree_societe",)},
                comparer_nombre, "durée de la société", "la durée de la société", "e"),
    ChampProfil("sigle", "sigle", {STATUTS: ("sigle",)},
                comparer_texte, "sigle", "le sigle"),
    ChampProfil("raison_d_etre", "raison_d_etre", {STATUTS: ("raison_d_etre",)},
                comparer_texte, "raison d'être", "la raison d'être", "e"),
    ChampProfil("objectifs_ess", "objectifs_ess", {STATUTS: ("objectifs_ess",)},
                comparer_texte, "objectifs ESS", "les objectifs ESS", "s"),
    # Le profil le porte sous `registered_city` (colonne `lieu_immatriculation`).
    ChampProfil("lieu_immatriculation", "registered_city", {STATUTS: ("rcs",)},
                comparer_texte, "lieu d'immatriculation", "le lieu d'immatriculation"),
)


def executer(contexte: ContexteAudit, precedents: list[Anomalie] | None = None) -> list[Anomalie]:
    precedents = precedents or []
    anomalies: list[Anomalie] = []
    non_comparables: list[str] = []
    deja_vu: set[tuple] = set()

    for bloc in contexte.blocs:
        for champ in CHAMPS:
            noms = champ.variables.get(contexte.document_type)
            if not noms:
                continue  # ce document n'imprime pas ce champ : rien à contrôler
            # Sans valeur par défaut : un attribut mal orthographié lève
            # `AttributeError` (visible, isolé par l'orchestrateur) au lieu de
            # lire `None` et de taire le champ pour tous les dossiers.
            valeur_profil = getattr(contexte.profil, champ.attribut)

            for figee in bloc.valeurs_nommees(noms, suffixe=champ.suffixe):
                libelle = bloc.titre

                # --- le projet n'a rien a opposer ------------------------
                # Une valeur absente du PROFIL n'est pas « non comparable » :
                # il n'y a rien a comparer. Le signaler produirait un rapport
                # d'ecretage sur chaque dossier dont le projet est incomplet.
                # C'est le perimetre du rapport qui porte l'information.
                if valeur_profil is None or not str(valeur_profil).strip():
                    continue

                cle_vue = (champ.cle, figee.code_section, figee.valeur)
                if cle_vue in deja_vu:
                    continue  # ex. `valeur_nominale#1..#4` identiques
                deja_vu.add(cle_vue)

                # --- la donnee n'a jamais ete saisie ---------------------
                if est_placeholder(figee.valeur):
                    if champ.placeholder_ailleurs:
                        continue
                    anomalies.append(_non_renseignee(champ, figee, libelle))
                    continue

                resultat = champ.comparateur(valeur_profil, figee.valeur)

                if resultat.non_comparable:
                    non_comparables.append(
                        f"{champ.avec_article} : profil {valeur_profil!r} / document {figee.valeur!r}"
                        + (f" ({resultat.motif})" if resultat.motif else "")
                    )
                    continue

                if resultat.different:
                    anomalies.append(_divergente(champ, figee, libelle, valeur_profil, resultat))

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


def _non_renseignee(champ: ChampProfil, figee, libelle: str) -> Anomalie:
    return Anomalie(
        code=f"identite_{champ.cle}_non_renseignee",
        message_court=f"{champ.libelle.capitalize()} jamais renseigné{champ.accord}",
        message=(
            f"Le document a été généré sans {champ.avec_article} : "
            f"à la place de la valeur, le texte porte « {figee.valeur} »."
        ),
        gravite=GRAVITE_BLOQUANT if champ.obligatoire_depot else GRAVITE_IMPORTANT,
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
        notes=[f"{champ.libelle.capitalize()} : mention obligatoire du dépôt."]
        if champ.obligatoire_depot
        else [],
    )


def _divergente(champ: ChampProfil, figee, libelle: str, valeur_profil, resultat) -> Anomalie:
    vivante = adresse_en_texte(valeur_profil)
    return Anomalie(
        code=f"identite_{champ.cle}_divergente",
        message_court=f"{champ.libelle.capitalize()} différent{champ.accord} du profil",
        message=(
            f"Le document porte {champ.avec_article} « {figee.valeur} », "
            f"votre profil indique « {vivante} »."
        ),
        gravite=GRAVITE_IMPORTANT,
        code_controle=CODE_CONTROLE,
        famille=FAMILLE_OBS,
        cible_type=CIBLE_VALEUR,
        cible=figee.code_section,
        cible_libelle=libelle,
        champ=figee.nom_variable,
        valeur_actuelle=str(figee.valeur),
        valeur_vivante=str(vivante),
        qui_intervient=QUI_ENTREPRENEUR,
        source=SOURCE_CODE,
        confiance=CONFIANCE_HAUTE,
        notes=[resultat.motif] if resultat.motif else [],
    )
