"""C-06 — Les dirigeants du document, et ceux du projet.

## Ce que le contrôle compare

| Source | Ce qu'elle porte |
|---|---|
| `nom_complet_premier_president` | `auto_nom_complet_associe` — le nom calculé pour le modèle |
| `duree_fonctions_premier_president` | `auto_duree_fonctions_officier` — `(durée non renseignée)` ou `12 ans` |
| `duree_fonctions_president` | un `choix` du modèle : `indéterminée`, … |
| `adresse_premier_president` | `auto_adresse_associe` |
| `company_officers` | `role`, `nom_complet`, `duree_fonctions` |

## Un président est presque toujours associé

Traiter un président absent de `company_officers` comme une anomalie simple
produirait un faux signalement sur la plupart des dossiers. Le contrôle ne
retient donc comme « hors projet » que les noms qu'on ne trouve **ni parmi les
dirigeants ni parmi les associés** — c'est la même règle que C-05, et c'est
délibéré.

## « indéterminée » n'est pas une durée manquante

C'est un **choix** fait dans le document. Le comparer à une durée numérique
produirait un faux signalement. Le contrôle distingue donc trois cas :

| Cas | Ce qu'il fait |
|---|---|
| les deux sont des durées | il compare les nombres |
| les deux sont le même texte | rien à signaler |
| l'un est une durée, l'autre pas | il le signale, et il **n'affirme pas** que l'un des deux est faux |

## La durée du projet est un texte libre

`duree_fonctions` vaut `12 ans` chez l'un et `indéterminée` chez l'autre. Une
comparaison caractère par caractère serait absurde ; un simple « différent »
serait un faux signalement. D'où `extraire_duree()`, qui ne rend un nombre que
si le texte en contient un, et rend `None` sinon — donc le contrôle peut dire
« je ne sais pas comparer » au lieu de deviner.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from functools import partial

from agents.document_audit_agent.anomalie import (
    CONFIANCE_HAUTE,
    CIBLE_VALEUR,
    GRAVITE_IMPORTANT,
    QUI_ENTREPRENEUR,
    SOURCE_CODE,
    FAMILLE_OBS,
    Anomalie,
)
from agents.document_audit_agent.compareurs import (
    comparer_adresse,
    comparer_chiffres,
    comparer_forme_juridique,
    comparer_nombre,
    comparer_texte,
    contient_nom,
    est_placeholder,
    extraire_duree,
    jetons,
)
from agents.document_audit_agent.contexte_audit import ContexteAudit

NOM = "coherence_dirigeants"
LIBELLE = "Dirigeants et durée des fonctions"
CODE_CONTROLE = "C-06"

VARIABLES_NOM = ("nom_complet_premier_president", "nom_complet_president")
VARIABLES_DUREE = (
    "duree_fonctions_premier_president",
    "duree_fonctions_president",
)
VARIABLE_ADRESSE = "adresse_premier_president"

# 1 an = 12 mois, 1 mois = 30 jours. Les mandats sont exprimés en années d'un
# côté et en mois de l'autre dans le corpus réel : sans conversion, `6 mois` et
# `1 an` seraient déclarés divergents alors que c'est le même mandat.
_EN_MOIS = {"annee": Decimal("12"), "mois": Decimal("1"), "jour": Decimal("1") / Decimal("30")}
TOLERANCE_MOIS = 1


@dataclass(frozen=True)
class ChampPresidentPM:
    """Un champ imprimé pour un président personne morale, et sa valeur vivante."""

    cle: str  # clé de `officiers_pm["president"]`
    variable: str  # variable figée du document
    comparateur: object
    libelle: str


_MONTANT = partial(comparer_nombre, tolerance=Decimal("0.01"))

CHAMPS_PRESIDENT_PM = (
    ChampPresidentPM("denomination_sociale", "denomination_sociale_premier_president", comparer_texte, "dénomination"),
    ChampPresidentPM("forme_juridique", "forme_juridique_premier_president", comparer_forme_juridique, "forme juridique"),
    ChampPresidentPM("capital_social", "capital_premier_president", _MONTANT, "capital"),
    ChampPresidentPM("siege_social", "siege_social_premier_president", comparer_adresse, "siège social"),
    ChampPresidentPM("siren", "numero_siren_premier_president", comparer_chiffres, "numéro SIREN"),
    ChampPresidentPM("representant", "nom_complet_representant_premier_president", comparer_texte, "représentant légal"),
    ChampPresidentPM("adresse", "adresse_representant_premier_president", comparer_adresse, "adresse"),
)


def _en_mois(duree: tuple[Decimal, str]) -> Decimal | None:
    facteur = _EN_MOIS.get(duree[1])
    return None if facteur is None else duree[0] * facteur


def _valeurs(contexte: ContexteAudit, noms: tuple[str, ...]) -> list[tuple]:
    trouvees: list[tuple] = []
    vus: set[tuple[int, str]] = set()
    for bloc in contexte.blocs:
        for figee in bloc.valeurs:
            if figee.nom_variable.split("#", 1)[0] not in noms:
                continue
            cle = (bloc.ordre, figee.nom_variable)
            if cle in vus:
                continue
            vus.add(cle)
            trouvees.append((bloc, figee))
    return trouvees


def _personnes_projet(contexte: ContexteAudit) -> list[str]:
    """Dirigeants, associés ET représentants légaux.

    Un président est presque toujours associé, donc traiter un président absent
    de `company_officers` comme une anomalie simple produirait un faux
    signalement sur la plupart des dossiers.
    """
    noms: list[str] = []
    for _role, nom, _d in contexte.profil.dirigeants:
        if nom:
            noms.append(nom)
    for nom, _p, _t, _pacte in contexte.profil.associes:
        if nom:
            noms.append(nom)
    noms.extend(contexte.profil.representants or [])
    return noms


def _connue(nom: str, connus: list[str]) -> bool:
    return any(contient_nom(connu, nom) or contient_nom(nom, connu) for connu in connus)


def _durees_projet(contexte: ContexteAudit, nom_doc: str) -> list[tuple[str, str]]:
    """Les durées que le projet associe à cette personne.

    On ne compare que les dirigeants dont le nom **correspond** : comparer la
    durée d'un président du projet à celle d'un autre dirigeant serait une
    fausse divergence construite de toutes pièces.
    """
    trouvees: list[tuple[str, str]] = []
    for role, nom, duree in contexte.profil.dirigeants:
        if not duree or not jetons(nom_doc):
            continue
        if not (jetons(nom) & jetons(nom_doc)):
            continue
        trouvees.append((role, duree))
    return trouvees


def executer(contexte: ContexteAudit, precedents: list[Anomalie] | None = None) -> list[Anomalie]:
    precedents = precedents or []
    anomalies: list[Anomalie] = []
    connus = _personnes_projet(contexte)
    noms_cites: set[tuple] = set()

    # ---------------------------------------- 1. les noms cites dans le document
    for bloc, figee in _valeurs(contexte, VARIABLES_NOM):
        nom = (figee.valeur or "").strip()
        if not nom:
            continue
        if est_placeholder(nom):
            anomalies.append(
                Anomalie(
                    code="dirigeant_non_renseigne",
                    message_court="Dirigeant jamais renseigné",
                    message=(
                        "Le document désigne un dirigeant mais le nom n'a jamais été "
                        f"renseigné : le texte porte « {figee.valeur} »."
                    ),
                    gravite=GRAVITE_IMPORTANT,
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_OBS,
                    cible_type=CIBLE_VALEUR,
                    cible=figee.code_section,
                    cible_libelle=bloc.titre,
                    champ=figee.nom_variable,
                    valeur_actuelle=str(figee.valeur),
                    qui_intervient=QUI_ENTREPRENEUR,
                    source=SOURCE_CODE,
                    confiance=CONFIANCE_HAUTE,
                )
            )
            continue

        mots = tuple(sorted(jetons(nom)))
        noms_cites.add(mots)
        if _connue(nom, connus):
            continue
        anomalies.append(
            Anomalie(
                code="dirigeant_hors_profil",
                message_court="Dirigeant absent du projet",
                message=(
                    f"Le document désigne « {nom} » comme dirigeant, mais ce nom "
                    f"n'apparaît ni parmi vos dirigeants ni parmi vos associés."
                ),
                gravite=GRAVITE_IMPORTANT,
                code_controle=CODE_CONTROLE,
                famille=FAMILLE_OBS,
                cible_type=CIBLE_VALEUR,
                cible=figee.code_section,
                cible_libelle=bloc.titre,
                champ=figee.nom_variable,
                valeur_actuelle=nom,
                qui_intervient=QUI_ENTREPRENEUR,
                source=SOURCE_CODE,
                confiance=CONFIANCE_HAUTE,
            )
        )

    # ------------------------------------------- 2. la duree des fonctions
    for bloc, figee in _valeurs(contexte, VARIABLES_DUREE):
        valeur = (figee.valeur or "").strip()
        if not valeur:
            continue
        if est_placeholder(valeur):
            anomalies.append(
                Anomalie(
                    code="duree_non_renseignee",
                    message_court="Durée des fonctions jamais renseignée",
                    message=(
                        "Le document prévoit la nomination d'un dirigeant dont la "
                        f"durée des fonctions n'a jamais été renseignée : « {figee.valeur} »."
                    ),
                    gravite=GRAVITE_IMPORTANT,
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_OBS,
                    cible_type=CIBLE_VALEUR,
                    cible=figee.code_section,
                    cible_libelle=bloc.titre,
                    champ=figee.nom_variable,
                    valeur_actuelle=str(figee.valeur),
                    qui_intervient=QUI_ENTREPRENEUR,
                    source=SOURCE_CODE,
                    confiance=CONFIANCE_HAUTE,
                    notes=[
                        "Un mandat sans durée est irrégulier : il faut une durée "
                        "exprimée ou une acceptation écrite du dirigeant.",
                    ],
                )
            )
            continue

        # le nom du dirigeant Designé dans ce meme bloc
        nom_bloc = next(
            (
                (f.valeur or "").strip()
                for f in bloc.valeurs
                if f.nom_variable.split("#", 1)[0] in VARIABLES_NOM
            ),
            "",
        )
        for role, duree_projet in _durees_projet(contexte, nom_bloc):
            resultat = _comparer_durees(duree_projet, valeur, figee)
            if resultat is None:
                continue
            code, message, incertitude = resultat
            if code is None:
                continue
            anomalies.append(
                Anomalie(
                    code=code,
                    message_court="Durée des fonctions différente du projet",
                    message=message.format(duree_projet=duree_projet, duree_doc=valeur),
                    gravite=GRAVITE_IMPORTANT,
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_OBS,
                    cible_type=CIBLE_VALEUR,
                    cible=figee.code_section,
                    cible_libelle=bloc.titre,
                    champ=figee.nom_variable,
                    valeur_actuelle=valeur,
                    qui_intervient=QUI_ENTREPRENEUR,
                    source=SOURCE_CODE,
                    confiance=CONFIANCE_HAUTE,
                    incertitude=incertitude.format(duree_projet=duree_projet, duree_doc=valeur),
                )
            )

    # ------------------------------ 3. un dirigeant du projet manque-t-il ?
    # Uniquement si le document nomme des dirigeants : sinon « absent » ne
    # voudrait rien dire, et on ne comparerait pas une liste a un vide.
    if noms_cites:
        bloc_ref = next(iter(_valeurs(contexte, VARIABLES_NOM)), None)
        for role, nom, _duree in contexte.profil.dirigeants:
            mots = jetons(nom)
            if not mots or tuple(sorted(mots)) in noms_cites:
                continue
            anomalies.append(
                Anomalie(
                    code="dirigeant_absent_document",
                    message_court="Dirigeant du projet absent du document",
                    message=(
                        f"« {nom} » est enregistré comme dirigeant de rôle « {role} » "
                        f"dans le projet, mais ce nom n'est cité dans aucun bloc de "
                        f"nomination du document."
                    ),
                    gravite=GRAVITE_IMPORTANT,
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_OBS,
                    cible_type=CIBLE_VALEUR,
                    cible=bloc_ref[0].code_section if bloc_ref else None,
                    cible_libelle=bloc_ref[0].titre if bloc_ref else None,
                    qui_intervient=QUI_ENTREPRENEUR,
                    source=SOURCE_CODE,
                    confiance=CONFIANCE_HAUTE,
                )
            )

    anomalies.extend(_controler_president_pm(contexte))
    return anomalies


def _controler_president_pm(contexte: ContexteAudit) -> list[Anomalie]:
    """4. Le président personne morale : valeur figée du document vs profil vivant.

    Pourquoi une table : sept champs au même schéma ; une boucle évite sept
    copies divergentes. Sans valeur vivante (pas de président PM), on s'abstient.
    """
    vivant = contexte.profil.officiers_pm.get("president") or {}
    if not vivant:
        return []
    anomalies: list[Anomalie] = []
    for champ in CHAMPS_PRESIDENT_PM:
        live = vivant.get(champ.cle)
        for bloc, figee in _valeurs(contexte, (champ.variable,)):
            valeur = (figee.valeur or "").strip()
            if not valeur:
                continue
            if est_placeholder(valeur):
                # Imprimé « (non renseigné) » : n'est une anomalie que si le profil
                # a bien la donnée (sinon rien à reprocher au document).
                if live in (None, ""):
                    continue
                code = f"dirigeant_pm_{champ.cle}_non_renseignee"
                court = f"Président personne morale : {champ.libelle} absent(e) du document"
                message = (
                    f"Le document n'indique pas {champ.libelle} du président "
                    f"personne morale alors que votre projet la connaît : « {live} »."
                )
            else:
                if live in (None, ""):
                    continue  # le générateur n'a rien non plus à comparer
                if not champ.comparateur(live, valeur).different:
                    continue
                code = f"dirigeant_pm_{champ.cle}_divergente"
                court = f"Président personne morale : {champ.libelle} différent(e) du projet"
                message = (
                    f"Le document indique « {valeur} » pour {champ.libelle} du "
                    f"président personne morale, votre projet indique « {live} »."
                )
            anomalies.append(
                Anomalie(
                    code=code,
                    message_court=court,
                    message=message,
                    gravite=GRAVITE_IMPORTANT,
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_OBS,
                    cible_type=CIBLE_VALEUR,
                    cible=figee.code_section,
                    cible_libelle=bloc.titre,
                    champ=figee.nom_variable,
                    valeur_actuelle=valeur,
                    valeur_vivante=str(live),
                    qui_intervient=QUI_ENTREPRENEUR,
                    source=SOURCE_CODE,
                    confiance=CONFIANCE_HAUTE,
                )
            )
    return anomalies


def _comparer_durees(profil: str, document: str, figee):
    """(code, message, incertitude) — ou `(None, …)` s'il n'y a rien à dire.

    La distinction importante : une durée numérique contre un choix non
    numérique (« indéterminée ») n'est **pas** une divergence affirmée. Le
    contrôle signale un écart de rédaction, il n'affirme pas que l'un des deux
    est faux — l'un des deux est un choix parfaitement valide.
    """
    texte = comparer_texte(profil, document)
    if texte.egal:
        return None, "", ""
    if texte.non_comparable:
        return None, "", ""

    d_profil = extraire_duree(profil)
    d_document = extraire_duree(document)

    if d_profil and d_document:
        m_profil = _en_mois(d_profil)
        m_document = _en_mois(d_document)
        if m_profil is None or m_document is None:
            return None, "", ""
        ecart = abs(m_profil - m_document)
        if ecart <= TOLERANCE_MOIS:
            return None, "", ""
        return (
            "duree_fonctions_divergente",
            (
                "Le document indique une durée des fonctions de « {duree_doc} » pour "
                "cette nomination, votre projet indique « {duree_projet} »."
            ),
            (
                "Écart de {} mois.".format(ecart.quantize(Decimal("0.1")))
            ),
        )

    # L'un est une durée, l'autre un choix non numérique. On signale l'écart
    # de rédaction sans affirmer qu'un des deux est faux.
    return (
        "duree_fonctions_non_comparable",
        (
            "Le document indique « {duree_doc} » pour la durée des fonctions de cette "
            "nomination, votre projet indique « {duree_projet} » : ce sont deux "
            "formes différentes (l'une est une durée chiffrée, l'autre un choix), "
            "donc l'écart n'est pas qualifiable."
        ),
        (
            "Durée chiffrée : {} / texte : {}. L'un des deux choix est légitime ; "
            "seul le document déposé fera foi.".format(
                d_document or d_profil or "aucune", "l'autre"
            )
        ),
    )
