"""Une anomalie : ce que l'audit trouve dans un document, et ce qu'il dit.

## Ce que ce n'est PAS

Ce n'est **pas un problème**. La nuance est importante, parce que le fichier
`document_generation_validation/probleme.py` utilise le mot depuis le 24/09/2026
et que les deux notions ne se recouvrent pas :

- un **problème** de validation est un défaut qui **bloque la generation**. Il a
  un correctif, il se applique en un clic, il disparait quand on regenere.
- une **anomalie** d'audit est une **observation**. La plupart ne sont pas des
  defauts : l'entrepreneur a souvent choisi deliberement ce que l'anomalie
  signale. Elle a donc un cycle de vie (`statut`), une confiance, et elle
  n'attend aucune action.

Une anomalie qui se pretenderait juridique alors qu'elle ne l'est pas serait
pire qu'une anomalie manquante : l'utilisateur s'arrêterait de chercher. D'où
les deux regles structurelles ci-dessous.

## Regle 1 -- jamais de verdict

Aucun champ ne dit si le document est valide, complet ou conforme. Le rapport
n'a pas de `verdict` : il a un `perimetre`, qui **enumere** ce qui a ete
verifie, et l'utilisateur peut recompter lui-meme. Un verdict qu'il ne peut pas
verifier, il ne leverification pas -- il cesse de chercher.

`message` ne doit donc jamais contenir « complet », « conforme », « valide »
au sens affirmatif. C'est une regle de test, pas une preference de style
(`tests/test_c01_enumeration.py`).

## Regle 2 -- la source et la confiance sont visibles par defaut

`source` (`code` / `llm` / `les_deux`) et `confiance` ne sont pas dans un
detail replie. C'est la contrepartie de l'absence de juriste : un controle
deterministe est une garantie, un controle LLM est une hypothese, et
l'interface doit rendre la difference immediate.

## Compatibilite avec `Probleme`

Les cinq premiers champs sont identiques a ceux de
`document_generation_validation.Probleme`, dans le meme ordre, ce qui rend la
conversion dans les deux sens triviale -- les controles C-07 et C-08 reutilisent
ces outils et produisent des `Probleme`, pas des `Anomalie`. Voir
`depuis_probleme()`.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Literal

# --- gravite : trois niveaux, pas deux -------------------------------
# `document_generation_validation` n'en a que deux (bloquant / avertissement),
# suffisants pour une question posee ou non. Un audit doit en prioriser, donc
# "important" separe le risque reel du confort de redaction.
GRAVITE_BLOQUANT = "bloquant"    # depot refuse, blocage en assemblee, illicite
GRAVITE_IMPORTANT = "important"  # risque reel, pas bloquant
GRAVITE_MINEUR = "mineur"        # perfectibilite, confort
GRAVITES = (GRAVITE_BLOQUANT, GRAVITE_IMPORTANT, GRAVITE_MINEUR)

# --- source : qui a produit l'anomalie -------------------------------
# Affchee par defaut. C'est ce qui distingue une garantie d'une hypothese.
SOURCE_CODE = "code"            # deterministe, reproductible
SOURCE_LLM = "llm"               # jugement automatique
SOURCE_LLM_ET_CODE = "les_deux"
SOURCES = (SOURCE_CODE, SOURCE_LLM, SOURCE_LLM_ET_CODE)

# --- cycle de vie ----------------------------------------------------
STATUT_OUVERT = "ouvert"                  # detectee, non traitee
STATUT_CORRIGEE = "corrigee"              # l'utilisateur a applique la correction
STATUT_SIGNALEE = "signalee_fausse"       # l'utilisateur la dit fausse
STATUT_IGNOREE = "ignoree"                # l'utilisateur a tranche "je garde"
STATUTS = (STATUT_OUVERT, STATUT_CORRIGEE, STATUT_SIGNALEE, STATUT_IGNOREE)

# --- famille : a quelle question l'anomalie repond (spec 1.3) ----------
# INT : le document se contredit-il lui-meme ?
# OBS : le document fige correspond-il encore au profil vivant du projet ?
# LEG : une mention imposee par la loi manque-t-elle ?
# Sans ce champ, la famille n'est deductible qu'en sachant quel tool a produit
# l'anomalie (`code_controle`) : le `perimetre` ne peut pas s'appuyer dessus.
FAMILLE_INT = "INT"
FAMILLE_OBS = "OBS"
FAMILLE_LEG = "LEG"
FAMILLES = (FAMILLE_INT, FAMILLE_OBS, FAMILLE_LEG)
Famille = Literal["INT", "OBS", "LEG"]

# --- cible : ou cliquer ---------------------------------------------
CIBLE_ARTICLE = "article"
CIBLE_CLAUSE = "clause"
CIBLE_VALEUR = "valeur"
CIBLE_DOCUMENT = "document"
CIBLE_PAGE = "page"                       # informations_legales, equipe_capital...
CIBLES = (CIBLE_ARTICLE, CIBLE_CLAUSE, CIBLE_VALEUR, CIBLE_DOCUMENT, CIBLE_PAGE)

# --- qui doit agir ----------------------------------------------------
QUI_ENTREPRENEUR = "entrepreneur"        # seul, en 2 minutes
QUI_ASSEMBLEE = "assemblee"              # adoption en assemblee generale
QUI_GREFFE = "greffe"                    # depot, publication RCS
QUI_NOTAIRE = "notaire"
QUI_AVOCAT = "avocat"
QUIS = (QUI_ENTREPRENEUR, QUI_ASSEMBLEE, QUI_GREFFE, QUI_NOTAIRE, QUI_AVOCAT)

CONFIANCE_HAUTE = "haute"
CONFIANCE_MOYENNE = "moyenne"
CONFIANCE_FAIBLE = "faible"
CONFIANCES = (CONFIANCE_HAUTE, CONFIANCE_MOYENNE, CONFIANCE_FAIBLE)

# Mots de verdict. Ils ne sont PAS interdis par eux-memes : « la liste des
# associes n'est pas complete » est un constat legitime, pas un verdict. Ce qui
# est interdit, c'est l'affirmation **globale** sur le document -- voir
# `Anomalie.a_un_verdict()`. Cette liste reste le vocabulaire de reference, et
# le controle C-01 s'y applique strictement (voir son propre test) : C-01 est le
# seul controle qui parle du document entier, donc le seul ou la regle brute
# s'applique sans faux positif.
MOTS_DE_VERDICT = ("complet", "conforme", "valide", "correct")

# Formulations d'un verdict global. Precises, parce qu'une detection par mot
# isole faux positives en français courant.
_VERDITS_GLOBAUX = (
    re.compile(r"votre\s+document\s+(?:est|sont)\s+\w*", re.IGNORECASE),
    re.compile(r"\b(?:le|ce)\s+document\s+(?:est|sont)\s+\w*", re.IGNORECASE),
    re.compile(r"\bstatuts\s+(?:sont?|est)\s+\w*", re.IGNORECASE),
    re.compile(r"\bpacte\s+(?:est|sont)\s+\w*", re.IGNORECASE),
    re.compile(r"aucun\s+probl[eè]me", re.IGNORECASE),
    re.compile(r"aucune\s+anomalie", re.IGNORECASE),
    re.compile(r"rien\s+[àa]\s+signaler", re.IGNORECASE),
    re.compile(r"aucun\s+point\s+[àa]\s+[vvr]érifier", re.IGNORECASE),
)


@dataclass
class Anomalie:
    """Une observation de l'audit sur un bloc precis d'un document."""

    # -- 5 champs identiques a `Probleme`, meme ordre (conversion triviale) --
    code: str
    """Identifiant stable et lisible, ex. `capital_divergent`. Sert aussi de
    cles dans le suivi de derive (voir `signalee_fausse_*`)."""

    message_court: str
    """Titre de ligne, 8 mots maximum. C'est ce qui est affiche dans la liste."""

    message: str
    """Explication en langage clair, 3 phrases maximum. NE PAS conclure."""

    gravite: str = GRAVITE_IMPORTANT
    cible_libelle: str | None = None
    # ------------------------------------------------------------------------

    # -- ou cliquer -----------------------------------------------------
    cible_type: str = CIBLE_DOCUMENT
    """`article` | `clause` | `valeur` | `document` | `page`.

    Toujours renseignee, `document` par defaut : une anomalie vise toujours
    quelque chose, et le pire qui puisse arriver a un rapport est une anomalie
    qui ne vise rien et que l'utilisateur ne sait pas ranger. Le cas le moins
    precis -- une remarque sur l'ensemble du document -- est donc explicitement
    la cible par defaut, pas l'absence de cible."""
    cible: str | None = None
    """Le `code_section` du gabarit, pour que le frontend ouvre le bon ecran.
    C'est la raison d'etre du rattachement de la phase 1 : sans lui, une
    anomalie ne peut pas etre traitee la ou elle se trouve."""
    cibles_additionnelles: list[dict] | None = None
    """Les autres blocs vises, en plus de `cible` (INT-3 : une contradiction en
    cite toujours au moins deux). Chaque element : `{cible_type, cible,
    cible_libelle}`, le meme triplet que la cible principale. `None` pour tous
    les controles a une seule cible : `cible` reste le bloc principal."""

    # -- quoi, et pourquoi ----------------------------------------------
    base_legale: str | None = None
    """Uniquement si la reference a ete retrouvee dans `clause_validity_criteria`
    ou `legal_texts`. Une base legale inventee engage l'editeur : si elle n'est
    pas verifiable, elle est supprimee et remplacee par une incertitude."""

    champ: str | None = None
    valeur_actuelle: str | None = None
    """La valeur imprimée / figée dans le document."""
    valeur_vivante: str | None = None
    """La valeur actuelle du profil du projet (OBS) : « imprimé : Paris /
    actuellement : Lyon », au lieu de la noyer dans le texte libre de `message`."""
    correction_proposee: str | None = None
    reformulation_proposee: str | None = None

    qui_intervient: str | None = None
    """Qui doit agir pour traiter l'anomalie. Repond a une question que
    `message` ne pose pas : "moi seul ou une assemblee generale"."""

    regle_resolution: str | None = None
    """En cas de conflit entre deux blocs, laquelle l'emporte et pourquoi.
    Alimente par le cache de doctrine, jamais par l'improvisation du modele."""

    # -- fiabilite, visible par defaut ------------------------------------
    famille: Famille = field(kw_only=True)
    """`INT` | `OBS` | `LEG`. OBLIGATOIRE, sans valeur par defaut : un defaut
    masquerait un oubli (toute anomalie serait silencieusement rangee dans la
    meme famille). Renseignee explicitement a la construction, meme dans un
    fichier qui melange plusieurs familles. Keyword-only : un champ sans defaut
    ne peut pas suivre des champs avec defaut autrement."""

    code_controle: str = ""
    """`C-01`..`C-12`. Tracabilite : permet de mesurer la derive d'un controle
    (voir les signalements) et de rejouer un rapport contre un autre prompt."""

    source: str = SOURCE_CODE
    confiance: str = CONFIANCE_MOYENNE
    incertitude: str | None = None
    """Ce que l'automatisation n'est pas sure de dire. Renseignee quand
    `confiance != haute`, et obligatoire si une base legale a ete supprimee."""

    # -- cycle de vie ----------------------------------------------------
    statut: str = STATUT_OUVERT
    signalee_fausse_le: str | None = None
    signalee_fausse_motif: str | None = None
    decidee_le: str | None = None

    # -- application en un clic, UNIQUEMENT si la valeur est certaine -----
    valeur_a_appliquer: dict | None = None
    """`{code_section, variable, valeur}`. Renseigne seulement si les trois
    conditions sont reunies : `source == 'code'`, la valeur est CALCULEE et non
    jugee, et son type est applicable. L'audit ne modifie jamais un document
    genere : il prepare, l'humain applique, et un NOUVEAU document est genere."""

    notes: list[str] = field(default_factory=list)

    explication: str | None = None
    """Complement pedagogique (4.B) : « pourquoi c'est un probleme ». Ecrit par le tool
    d'explication, JAMAIS par le tool de detection, et jamais dans `message` : les faits
    restent ceux du code. `None` = pas d'explication (hors perimetre du tool, ou echec)."""

    def to_dict(self) -> dict:
        return asdict(self)

    # ------------------------------------------------------------ verifs

    def a_un_verdict(self) -> str | None:
        """Detecte une affirmation GLOBALE sur le document. `None` si le message
        decrit, sinon la formulation fautive.

        Le rapport doit enoncer, pas conclure. Un verdict que l'utilisateur ne
        peut pas verifier l'amene a arreter de chercher -- c'est le risque
        dominant de l'exercice, plus grave qu'une fausse alerte, qu'un
        utilisateur verifie en deux minutes et continue.

        On ne peut pas interdire les mots `complet` / `conforme` / `valide` :
        « la liste des associes n'est pas complete » est un constat exact. Ce
        qui est interdit, c'est l'affirmation sur LE DOCUMENT."""
        for texte in (self.message_court, self.message):
            for motif in _VERDITS_GLOBAUX:
                trouve = motif.search(texte or "")
                if trouve:
                    return f"{trouve.group(0)!r} (message={texte!r})"
        return None

    def incoherences(self) -> list[str]:
        """Les regles que l'anomalie doit respecter. Retourne la liste des
        manquements : c'est l'assertion de l'agent, appelee a l'ecriture dans
        la base et dans les tests."""
        manquements: list[str] = []
        verdict = self.a_un_verdict()
        if verdict:
            manquements.append(f"verdict global dans le message : {verdict}")
        if self.famille not in FAMILLES:
            manquements.append(f"famille inconnue : {self.famille!r}")
        if self.gravite not in GRAVITES:
            manquements.append(f"gravite inconnue : {self.gravite!r}")
        if self.cible_type not in CIBLES:
            manquements.append(f"cible_type inconnu : {self.cible_type!r}")
        if self.cibles_additionnelles is not None:
            if not self.cibles_additionnelles:
                manquements.append("cibles_additionnelles vide : mettre None, pas une liste vide")
            for i, c in enumerate(self.cibles_additionnelles, start=1):
                if not isinstance(c, dict) or c.get("cible_type") not in CIBLES:
                    manquements.append(f"cibles_additionnelles[{i}] : cible_type absent ou inconnu")
                elif not (c.get("cible") or c.get("cible_libelle")):
                    manquements.append(f"cibles_additionnelles[{i}] : ni cible ni cible_libelle")
        if self.source not in SOURCES:
            manquements.append(f"source inconnue : {self.source!r}")
        if self.statut not in STATUTS:
            manquements.append(f"statut inconnu : {self.statut!r}")
        if self.qui_intervient and self.qui_intervient not in QUIS:
            manquements.append(f"qui_intervient inconnu : {self.qui_intervient!r}")
        if self.confiance not in CONFIANCES:
            manquements.append(f"confiance inconnue : {self.confiance!r}")
        if not self.code_controle:
            manquements.append("code_controle vide : anomalie non tracable")
        if len(self.message_court.split()) > 8:
            manquements.append(
                f"message_court trop long ({len(self.message_court.split())} mots, max 8)"
            )
        if self.source == SOURCE_LLM and self.confiance == CONFIANCE_HAUTE:
            manquements.append(
                "confiance 'haute' sur une source LLM : jamais par defaut, "
                "et un LLM ne rend pas une garantie"
            )
        if self.source == SOURCE_LLM and not self.incertitude:
            manquements.append("source LLM sans incertitude : le doute doit etre dit")
        if self.valeur_a_appliquer and self.source != SOURCE_CODE:
            manquements.append(
                "valeur_a_appliquer sur une source non deterministe : "
                "l'audit propose, il n'applique pas"
            )
        if self.base_legale and self.incertitude is None and self.source == SOURCE_LLM:
            manquements.append("base legale proposee par un LLM sans incertitude")
        return manquements

    @property
    def est_ouvrable(self) -> bool:
        """Vrai si le frontend peut emmener l'utilisateur a l'anomalie."""
        return bool(self.cible) and self.cible_type in (CIBLE_ARTICLE, CIBLE_CLAUSE, CIBLE_VALEUR)


def depuis_probleme(
    probleme, code_controle: str, cible_type: str | None = None, *, famille: Famille
) -> Anomalie:
    """Convertit un `Probleme` de la validation preventive en `Anomalie`.

    Les controles C-07 (coherence entre variables) et C-08 (criteres, renvois,
    placeholders) reutilisent les tools de `document_generation_validation` et
    produisent donc des `Probleme`. Cette fonction est le seul endroit ou les
    deux formats se touchent.

    Mapping de gravite : bloquant -> bloquant, avertissement -> important. Un
    `avertissement` de la validation Preventive signifie "l'utilisateur peut
    continuer malgre tout" ; en audit il devient un risque reel, donc
    `important` plutot que `mineur`. On ne descend jamais a `mineur` par
    defaut : `mineur` doit etre choisi, jamais subi.
    """
    return Anomalie(
        code=probleme.code,
        message_court=probleme.message_court,
        message=probleme.message,
        gravite=(
            GRAVITE_BLOQUANT
            if probleme.gravite == "bloquant"
            else GRAVITE_IMPORTANT
        ),
        cible_libelle=probleme.cible_libelle,
        cible_type=cible_type or probleme.cible_type,
        cible=probleme.cible,
        base_legale=probleme.base_legale,
        champ=probleme.champ,
        valeur_actuelle=probleme.valeur_actuelle,
        correction_proposee=probleme.correction_proposee,
        reformulation_proposee=probleme.reformulation_proposee,
        code_controle=code_controle,
        famille=famille,
        # Un tool de validation deterministe, sauf `controle_juridique_attente`
        # qui appelle un LLM -- l'appelant le precise via `source`.
        source=SOURCE_CODE,
        confiance=CONFIANCE_HAUTE,
        # `valeur_a_appliquer` du Probleme est VOLONTAIREMENT abandonne : il ne
        # vaut que pour une correction appliquee a une session de redaction,
        # ce qui est impossible sur un document deja genere.
    )
