"""C-05 — Les associés du document, et ceux du projet.

## Ce que le contrôle compare

| Source | Ce qu'elle porte |
|---|---|
| `repartition_fondateurs` | `"ghaya ammari : 70.00 %\\nAhmed ali : 20.00 %"` — qui a quel pourcentage |
| `identite_apporteur_numeraire#N` | les noms des apporteurs, un par associé |
| `signatures_associes` | les noms en bas de page, qui signent |
| `project_associates` | `nom_complet`, `pourcentage_capital` |

Trois questions, distinctes, et trois anomalies distinctes :

1. **Un nom du document est-il dans le projet ?** → `associe_hors_profil`
2. **Un associé du projet est-il dans le document ?** → `associe_absent_document`
3. **Le pourcentage dit par le document est-il celui du projet ?** →
   `associe_pourcentage_divergent`

Plus une vérification arithmétique qui ne dépend d'aucune des deux sources :
**la répartition totalise-t-elle 100 % ?** Le pacte des fondateurs définit par
construction que les fondateurs detiennent 100 % du capital — c'est un fait de
droit, pas une preference de l'outil. Un total de 90 % est donc une anomalie
qu'on peut trouver sans lire le projet.

## Pourquoi l'ordre des mots ne compte pas

`AMMARI Ghaya` côté projet et `ghaya ammari` côté document, c'est la même
personne. La comparaison se fait sur l'ensemble des mots, pas sur la chaîne :
sinon chaque contrôle signalait une divergence là où il n'y a qu'un ordre
différent. C'est une normalisation **délibérée** : elle accepte un réordonnancement,
elle n'accepte pas un nom différent.

## Un associé du projet peut être dirigeant

Le président d'une SAS est presque toujours associé. Traiter un président absent
de `project_associates` comme une anomalie produirait un faux signalement sur
presque tous les dossiers. Le contrôle ne retient donc comme « hors profil »
que les noms qu'on ne trouve **ni parmi les associés ni parmi les dirigeants**.

## Ce que le contrôle ne conclut pas

Il ne dit pas qu'un associé « doit » être là. Il dit qu'un nom cité dans un
document déposé n'apparaît nulle part dans le projet — fait vérifiable, et
suffisant pour demander à l'utilisateur de vérifier.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from functools import partial

from agents.document_audit_agent.anomalie import (
    CONFIANCE_HAUTE,
    CIBLE_VALEUR,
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
    comparer_nombre,
    comparer_texte,
    contient_nom,
    est_placeholder,
    extraire_repartition,
    jetons,
)
from agents.document_audit_agent.contexte_audit import ContexteAudit
from agents.document_audit_agent.parseur_parties import lire_parties

NOM = "coherence_associes"
LIBELLE = "Associés et répartition du capital"
CODE_CONTROLE = "C-05"

# La variable qui porte « qui a quel pourcentage ». Présente sur les deux types
# de document : c'est elle qui permet la comparaison chiffrée.
VARIABLE_REPARTITION = "repartition_fondateurs"
# Les noms des apporteurs, un par associé. Le suffixe `#N` distingue l'associé
# sans le nommer -- et le gabarit ne dit pas qui est qui, donc on ne l'invente pas.
BASE_APPORTEUR = "identite_apporteur_numeraire"
# Les noms qui signent, en clôture.
VARIABLE_SIGNATURES = "signatures_associes"

# --- champs personnels de l'en-tête (lus dans le TEXTE imprimé) -------------
# L'en-tête n'est pas persisté dans les valeurs figées : voir parseur_parties.
_MONTANT = partial(comparer_nombre, tolerance=Decimal("0.01"))


@dataclass(frozen=True)
class ChampAssocie:
    cle: str  # clé du parseur ET de `profil.associes_details`
    comparateur: object
    libelle: str
    documents: tuple[str, ...]  # documents dont l'en-tête imprime ce champ


_TOUS = ("statuts", "pacte_fondateurs")
_STATUTS = ("statuts",)

CHAMPS_PP = (
    ChampAssocie("date_naissance", comparer_texte, "date de naissance", _TOUS),
    ChampAssocie("adresse", comparer_adresse, "adresse", _TOUS),
    ChampAssocie("lieu_naissance", comparer_texte, "lieu de naissance", _STATUTS),
    ChampAssocie("situation_et_regime_matrimonial", comparer_texte, "situation matrimoniale", _STATUTS),
)
CHAMPS_PM = (
    ChampAssocie("type_societe", comparer_forme_juridique, "forme juridique", _TOUS),
    ChampAssocie("capital_social", _MONTANT, "capital", _TOUS),
    ChampAssocie("siege_social", comparer_adresse, "siège social", _TOUS),
    ChampAssocie("lieu_immatriculation", comparer_texte, "lieu d'immatriculation", _TOUS),
    ChampAssocie("numero_siren", comparer_chiffres, "numéro SIREN", _TOUS),
    ChampAssocie("representant", comparer_texte, "représentant légal", _TOUS),
    ChampAssocie("representant_qualite", comparer_texte, "qualité du représentant", _TOUS),
)

TOTAL_ATTENDU = Decimal("100")
TOLERANCE = Decimal("0.01")


def _valeurs(contexte: ContexteAudit, nom: str) -> list[tuple]:
    """(bloc, valeur figée) pour une variable, suffixe `#N` accepté."""
    trouvees: list[tuple] = []
    vus: set[tuple[int, str]] = set()
    for bloc in contexte.blocs:
        for figee in bloc.valeurs:
            if figee.nom_variable.split("#", 1)[0] != nom:
                continue
            cle = (bloc.ordre, figee.nom_variable)
            if cle in vus:
                continue
            vus.add(cle)
            trouvees.append((bloc, figee))
    return trouvees


def _memes_personne(a: str, b: str) -> bool:
    """Deux écritures du même nom. L'ordre des mots ne compte pas, le nom si."""
    return contient_nom(a, b) or contient_nom(b, a)


def _noms_connus(contexte: ContexteAudit) -> list[str]:
    """Les personnes que le projet connaît.

    Associés, dirigeants ET représentants légaux : le document écrit
    « Logo life, représentée par Ali be anli » alors que le projet enregistre
    l'associée « Logo life » et son représentant « be anli ». Sans les
    représentants, C-05 concluait que le signataire était inconnu du projet sur
    les six statuts du coffre-fort.
    """
    noms: list[str] = []
    for nom, _p, _t, _pacte in contexte.profil.associes:
        if nom:
            noms.append(nom)
    for _role, nom, _d in contexte.profil.dirigeants:
        if nom:
            noms.append(nom)
    noms.extend(contexte.profil.representants or [])
    return noms


def _connue(nom: str, connus: list[str]) -> bool:
    return any(_memes_personne(connu, nom) for connu in connus)


# La mention de rôle qui accompagne parfois un signataire :
# « Logo life, représentée par Ali be anli ». Le nom de l'associée et celui de son
# représentant sont DEUX personnes, à vérifier séparément : les confondre en un
# seul « signataire » rend le signalement à la fois imprécis et, dans le cas
# réel du coffre-fort, faux.
_RE_MENTION_ROLE = re.compile(
    r"^\s*(?P<nom>.+?)\s*,?\s*(?:représenté|représentée|represente|representee)\s+"
    r"(?:par|par son|par sa)\s+(?P<representant>.+?)\s*$",
    re.IGNORECASE,
)


def _noms_signatures(texte: str | None) -> list[str]:
    """Les noms de la clôture, mentions de rôle comprises.

    `signatures_associes` vaut, dans le coffre-fort :

        ghaya ammari
        Signature : ______________________

        Ahmed ali
        Signature : ______________________

        Logo life, représentée par Ali be anli
        Signature : ______________________

    Deux règles, toutes deux **positionnelles** :

    - une ligne est un signataire si la prochaine ligne non vide est une ligne
      de signature. Une règle lexicale (« toute ligne sans le mot signature »)
      prendrait une mention pour un nom et signalerait une personne imaginaire ;
    - si la ligne porte une mention de rôle, elle désigne DEUX personnes. On les
      rend toutes les deux, pour que chacune soit vérifiée pour elle-même.
    """
    if not texte or est_placeholder(texte):
        return []
    lignes = [ligne.strip() for ligne in texte.splitlines()]
    noms: list[str] = []
    for i, ligne in enumerate(lignes):
        if not ligne or "signature" in ligne.lower():
            continue
        suivante = next((autre for autre in lignes[i + 1:] if autre), "")
        if "signature" not in suivante.lower():
            continue
        mention = _RE_MENTION_ROLE.match(ligne)
        if mention:
            nom = mention.group("nom").strip()
            representant = mention.group("representant").strip()
            if nom:
                noms.append(nom)
            if representant:
                noms.append(representant)
        else:
            noms.append(ligne)
    return noms


def executer(contexte: ContexteAudit, precedents: list[Anomalie] | None = None) -> list[Anomalie]:
    precedents = precedents or []
    anomalies: list[Anomalie] = []
    connus = _noms_connus(contexte)

    # ---------------------------------------------------------- 1. la repartition
    for bloc, figee in _valeurs(contexte, VARIABLE_REPARTITION):
        if est_placeholder(figee.valeur):
            anomalies.append(
                Anomalie(
                    code="repartition_non_renseignee",
                    message_court="Répartition du capital jamais renseignée",
                    message=(
                        "Le document a été généré sans répartition du capital entre "
                        f"associés : le texte porte « {figee.valeur} »."
                    ),
                    gravite=GRAVITE_IMPORTANT,
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_INT,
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

        parts = extraire_repartition(figee.valeur)
        if not parts:
            # Impossible a trancher : on le dit, on ne devine pas qui a quoi.
            anomalies.append(
                Anomalie(
                    code="repartition_non_decomposable",
                    message_court="Répartition illisible",
                    message=(
                        "La répartition du capital enregistrée pour cette section n'a "
                        "pas pu être décomposée en parts, donc aucun associé n'a pu "
                        "être comparé au projet."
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
                    incertitude=f"Valeur brute : {figee.valeur!r}",
                )
            )
            continue

        # --- 1a. un nom du document est-il dans le projet ? --------------
        for part in parts:
            if _connue(part.nom, connus):
                continue
            anomalies.append(
                Anomalie(
                    code="associe_hors_profil",
                    message_court="Associé du document absent du projet",
                    message=(
                        f"Le document attribue {part.pourcentage if part.pourcentage is not None else 'une part'} "
                        f"du capital à « {part.nom} », mais ce nom n'apparaît ni parmi vos "
                        f"associés ni parmi vos dirigeants dans le projet."
                    ),
                    gravite=GRAVITE_IMPORTANT,
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_OBS,
                    cible_type=CIBLE_VALEUR,
                    cible=figee.code_section,
                    cible_libelle=bloc.titre,
                    champ=figee.nom_variable,
                    valeur_actuelle=part.brut,
                    qui_intervient=QUI_ENTREPRENEUR,
                    source=SOURCE_CODE,
                    confiance=CONFIANCE_HAUTE,
                )
            )

        # --- 1b. le total est-il 100 % ? --------------------------------
        # Fait de droit, pas de preference : le pacte des fondateurs separe
        # l'integralite du capital aux fondateurs. Aucun profil n'est needed.
        totaux = [p.pourcentage for p in parts if p.pourcentage is not None]
        if totaux and len(totaux) == len(parts):
            total = sum(totaux)
            if abs(total - TOTAL_ATTENDU) > TOLERANCE:
                anomalies.append(
                    Anomalie(
                        code="repartition_totale_incoherente",
                        message_court="Répartition qui ne totalise pas 100 %",
                        message=(
                            f"La répartition du capital affichée dans le document totalise "
                            f"{total} %, alors que les fondateurs doivent se partager "
                            f"l'intégralité du capital."
                        ),
                        gravite=GRAVITE_IMPORTANT,
                        code_controle=CODE_CONTROLE,
                        famille=FAMILLE_INT,
                        cible_type=CIBLE_VALEUR,
                        cible=figee.code_section,
                        cible_libelle=bloc.titre,
                        champ=figee.nom_variable,
                        valeur_actuelle=str(total),
                        qui_intervient=QUI_ENTREPRENEUR,
                        source=SOURCE_CODE,
                        confiance=CONFIANCE_HAUTE,
                        notes=[
                            f"{len(parts)} part(s) : "
                            + ", ".join(f"{p.nom} {p.pourcentage} %" for p in parts[:6]),
                        ],
                    )
                )

        # --- 1c. le pourcentage dit est-il celui du projet ? -------------
        for part in parts:
            if part.pourcentage is None or not part.pourcentage:
                continue
            attendu = next(
                (
                    pct
                    for nom, pct, _t, _p in contexte.profil.associes
                    if pct is not None and _memes_personne(nom, part.nom)
                ),
                None,
            )
            if attendu is None:
                continue
            if abs(attendu - part.pourcentage) > TOLERANCE:
                anomalies.append(
                    Anomalie(
                        code="associe_pourcentage_divergent",
                        message_court="Partage du capital différent du projet",
                        message=(
                            f"Le document attribue {part.pourcentage} % du capital à "
                            f"« {part.nom} », votre projet indique {attendu} %."
                        ),
                        gravite=GRAVITE_IMPORTANT,
                        code_controle=CODE_CONTROLE,
                        famille=FAMILLE_OBS,
                        cible_type=CIBLE_VALEUR,
                        cible=figee.code_section,
                        cible_libelle=bloc.titre,
                        champ=figee.nom_variable,
                        valeur_actuelle=str(part.pourcentage),
                        qui_intervient=QUI_ENTREPRENEUR,
                        source=SOURCE_CODE,
                        confiance=CONFIANCE_HAUTE,
                    )
                )

    # --------------------------------------- 2. les apporteurs cites, hors profil
    for bloc, figee in _valeurs(contexte, BASE_APPORTEUR):
        nom = (figee.valeur or "").strip()
        if not nom or est_placeholder(nom):
            continue
        if _connue(nom, connus):
            continue
        anomalies.append(
            Anomalie(
                code="apporteur_hors_profil",
                message_court="Apporteur absent du projet",
                message=(
                    f"Le document désigne « {nom} » comme apporteur en numéraire, mais "
                    f"ce nom n'apparaît ni parmi vos associés ni parmi vos dirigeants."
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

    # ------------------------------------------ 3. les signataires, hors profil
    for bloc, figee in _valeurs(contexte, VARIABLE_SIGNATURES):
        for nom in _noms_signatures(figee.valeur):
            if _connue(nom, connus):
                continue
            anomalies.append(
                Anomalie(
                    code="signataire_hors_profil",
                    message_court="Signataire absent du projet",
                    message=(
                        f"Le document prévoit la signature de « {nom} », qui n'apparaît "
                        f"ni parmi vos associés ni parmi vos dirigeants dans le projet."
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

    # ---------------------------- 4. un associe du projet manque-t-il ?
    # On ne le signale que si le document nomme des associes : sinon on n'a
    # aucune repartition contre laquelle comparer, et « absent » ne veut rien dire.
    nommes = {
        tuple(sorted(jetons(p.nom)))
        for _, figee in _valeurs(contexte, VARIABLE_REPARTITION)
        for p in extraire_repartition(figee.valeur)
        if jetons(p.nom)
    }
    nommes |= {
        tuple(sorted(jetons((figee.valeur or "").strip())))
        for _, figee in _valeurs(contexte, BASE_APPORTEUR)
        if jetons((figee.valeur or "").strip())
    }
    if nommes:
        bloc_ref = next(iter(_valeurs(contexte, VARIABLE_REPARTITION)), None)
        for nom, _pct, _t, _pacte in contexte.profil.associes:
            mots = jetons(nom)
            if not mots or tuple(sorted(mots)) in nommes:
                continue
            anomalies.append(
                Anomalie(
                    code="associe_absent_document",
                    message_court="Associé du projet absent du document",
                    message=(
                        f"« {nom} » figure dans vos associés du projet mais n'est cité "
                        f"dans aucune répartition du capital du document."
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
    anomalies.extend(_controler_champs_personnels(contexte))
    return anomalies


def _vivant_texte(valeur) -> str | None:
    """La valeur vivante telle qu'imprimée : une date en JJ/MM/AAAA."""
    if valeur is None or valeur == "":
        return None
    if hasattr(valeur, "strftime"):
        return valeur.strftime("%d/%m/%Y")
    return str(valeur)


def _controler_champs_personnels(contexte: ContexteAudit) -> list[Anomalie]:
    """5. Les champs personnels de chaque associé : en-tête imprimé vs profil vivant.

    On lit le TEXTE du document (l'en-tête n'est pas persisté en valeurs figées).
    Abstentions volontaires, jamais de devinette : en-tête introuvable, partie
    qui ne colle à aucun patron, associé imprimé inconnu du projet (déjà signalé
    par `associe_hors_profil`), valeur vivante absente.
    """
    details = contexte.profil.associes_details
    if not details:
        return []
    anomalies: list[Anomalie] = []
    for partie in lire_parties(contexte.texte_complet(), contexte.document_type):
        associe = next(
            (d for d in details if any(_memes_personne(n, partie.nom) for n in d["noms"])),
            None,
        )
        if associe is None:
            continue
        # Cohérence de type : un associé PP imprimé avec le patron PM (ou
        # l'inverse) est une divergence de fond, pas un champ à comparer.
        if associe["type_personne"] != partie.type_personne:
            continue
        champs = CHAMPS_PM if partie.type_personne == "personne_morale" else CHAMPS_PP
        bloc = next((b for b in contexte.blocs if partie.nom.lower() in (b.texte or "").lower()), None)
        for champ in champs:
            if contexte.document_type not in champ.documents:
                continue
            vivant = _vivant_texte(associe.get(champ.cle))
            imprime = partie.champs.get(champ.cle)
            if vivant is None or imprime is None:
                continue
            if est_placeholder(imprime):
                code = f"associe_{champ.cle}_non_renseignee"
                court = f"Associé : {champ.libelle} absent(e) du document"
                message = (
                    f"Le document n'indique pas {champ.libelle} de « {partie.nom} » "
                    f"alors que votre projet la connaît : « {vivant} »."
                )
            else:
                if not champ.comparateur(vivant, imprime).different:
                    continue
                code = f"associe_{champ.cle}_divergente"
                court = f"Associé : {champ.libelle} différent(e) du projet"
                message = (
                    f"Le document indique « {imprime} » pour {champ.libelle} de "
                    f"« {partie.nom} », votre projet indique « {vivant} »."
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
                    cible=bloc.code_section if bloc else None,
                    cible_libelle=bloc.titre if bloc else None,
                    champ=champ.cle,
                    valeur_actuelle=imprime,
                    valeur_vivante=vivant,
                    qui_intervient=QUI_ENTREPRENEUR,
                    source=SOURCE_CODE,
                    confiance=CONFIANCE_HAUTE,
                )
            )
    return anomalies
