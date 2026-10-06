"""Extraction des obligations de contenu d'un document depuis des articles de loi
(service 1.1.17, contrôle C-01) — voie « LLM », à comparer à la voie manuelle.

Trois étapes, chacune sur un objet précis :

1. `extraire_candidats` — UN appel par article : le modèle liste ce que l'article
   impose aux statuts, avec la phrase EXACTE qui le fonde et la nature de
   l'obligation (obligatoire / conditionnelle / facultative).
2. `verifier_extrait` — PAR CODE, jamais par le modèle : l'extrait doit figurer
   dans le texte de l'article. Un extrait introuvable est rejeté. C'est le
   garde-fou contre l'invention : le modèle ne peut pas citer une phrase que la
   loi ne contient pas.
3. `consolider` — UN appel pour tout : regroupe les candidats qui disent la même
   chose (la durée vient de 3 articles). Le code réimpose ensuite que chaque
   candidat soit dans un groupe exactement : un oubli du modèle devient un groupe
   à part, jamais une obligation perdue.

Le modèle est INJECTÉ (`appel(prompt) -> str`) : ce module ne connaît ni Groq ni
la base, il se teste hors ligne avec un faux modèle. Les obligations
conditionnelles et facultatives sont écartées (listées à part, pas supprimées) :
les imposer à tous les documents produirait de faux « manquants ».
"""
import json
import re
from dataclasses import dataclass, field
from typing import Callable

AppelLLM = Callable[[str], str]

NATURE_OBLIGATOIRE = "obligatoire"
NATURES = (NATURE_OBLIGATOIRE, "conditionnelle", "facultative")

PROMPT_EXTRACTION = """Voici le texte d'un article de loi français qui encadre le contenu des statuts d'une société par actions simplifiée (SAS).

Article : {article}

Liste ce que cet article impose aux STATUTS (ce que les statuts doivent déterminer, fixer, indiquer ou contenir). Quand une phrase énumère plusieurs éléments (« la forme, l'objet, le siège… »), fais UNE obligation par élément, avec la même phrase de l'article comme extrait. Pour chaque obligation :
- "obligation" : une phrase commençant par « Les statuts », qui reprend les termes de l'article sans rien y ajouter. C'est CE champ qui est reformulé : jamais l'extrait ;
- "extrait" : le membre de phrase EXACT de l'article qui la fonde, copié caractère pour caractère, sans reformuler ni corriger. Ne remplace jamais un pronom (« Ils », « Elles ») par un nom : copie-le tel quel, même si le sens paraît moins clair hors contexte ;
- "nature" : "obligatoire" si elle s'impose dans tous les cas ; "conditionnelle" si elle ne s'impose que dans un cas particulier : soit l'article le dit (« en cas de », « lorsque », « si », associé unique…), soit la mention n'existe que si un fait particulier existe (par exemple des apports en nature, des avantages particuliers consentis, une restriction de cession) ; "facultative" si l'article dit que les statuts « peuvent » ou si la disposition est une possibilité.

N'invente rien qui ne figure pas dans l'article. Si l'article n'impose aucune obligation de contenu aux statuts, réponds avec une liste vide.

Réponds uniquement en JSON : {{"obligations": [{{"obligation": "...", "extrait": "...", "nature": "obligatoire"}}]}}

Texte :
{texte}
"""

PROMPT_CONSOLIDATION = """Voici des obligations de contenu des statuts d'une SAS, extraites d'articles de loi différents. Certaines disent la même chose (même sujet : par exemple la durée de la société) et viennent de plusieurs articles.

Regroupe uniquement celles qui portent sur le MÊME sujet précis. Ne fusionne jamais deux sujets différents (la forme et la durée sont deux obligations distinctes). Pour chaque groupe, écris une phrase unique commençant par « Les statuts », fidèle aux phrases du groupe.

Chaque numéro doit apparaître dans exactement un groupe.

Réponds uniquement en JSON : {{"groupes": [{{"obligation": "...", "indices": [0, 3]}}]}}

Obligations :
{liste}
"""


class ExtractionError(Exception):
    """Réponse du modèle inexploitable, même après une nouvelle tentative."""


@dataclass(frozen=True)
class ArticleSource:
    code_source: str
    article_numero: str
    texte_brut: str

    @property
    def libelle(self) -> str:
        return f"{self.code_source} {self.article_numero}"


@dataclass(frozen=True)
class Candidat:
    obligation: str
    extrait: str
    nature: str
    code_source: str
    article_numero: str


@dataclass
class ResultatExtraction:
    obligatoires: list[Candidat] = field(default_factory=list)
    ecartees: list[Candidat] = field(default_factory=list)  # conditionnelles / facultatives
    rejetees: list[tuple[Candidat, str]] = field(default_factory=list)  # (candidat, raison)


# ----------------------------------------------------------------- vérification
def _normaliser(texte: str) -> str:
    """Espaces, apostrophes et guillemets typographiques ramenés à une forme
    commune : on compare le sens des caractères, pas la mise en forme."""
    texte = texte.replace("’", "'").replace("‘", "'").replace(" ", " ")
    texte = texte.replace("«", '"').replace("»", '"')
    texte = re.sub("[\u2010-\u2015]", "-", texte)  # tirets insécables / typographiques
    return re.sub(r"\s+", " ", texte).strip().lower()


def verifier_extrait(extrait: str, texte_article: str) -> bool:
    """L'extrait figure-t-il dans l'article ? Un extrait vide est rejeté."""
    cible = _normaliser(extrait or "")
    return bool(cible) and cible in _normaliser(texte_article)


# Mots-nombres ("un"/"une" exclus : ce sont surtout des articles).
_MOTS_NOMBRE = {
    "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze", "treize",
    "quatorze", "quinze", "seize", "vingt", "trente", "quarante", "cinquante", "soixante", "cent",
    "cents", "mille",
}


def _nombres(texte: str) -> set[str]:
    jetons = re.findall(r"[a-zà-ÿ0-9]+(?:-[a-zà-ÿ0-9]+)*", _normaliser(texte))
    return {j for j in jetons if any(p.isdigit() or p in _MOTS_NOMBRE for p in j.split("-"))}


def nombres_coherents(phrase: str, extraits: list[str]) -> bool:
    """Tout nombre écrit dans la phrase d'obligation figure-t-il dans un extrait ?

    Le modèle reformule la phrase d'obligation (jamais l'extrait, vérifié à part) :
    sans ce contrôle, il peut y glisser un chiffre faux (« quatre-vingt-neuf ans »
    au lieu de « quatre-vingt-dix-neuf ») tout en citant un extrait exact. C'est le
    seul défaut de ce type observé ; les autres mots reformulés se relisent."""
    permis: set[str] = set()
    for extrait in extraits:
        permis |= _nombres(extrait)
    return _nombres(phrase) <= permis


# ------------------------------------------------------------------------ JSON
def _lire_json(brut: str) -> dict:
    brut = (brut or "").strip()
    brut = re.sub(r"^```(?:json)?\s*|\s*```$", "", brut)
    try:
        valeur = json.loads(brut)
    except ValueError as exc:
        raise ExtractionError(f"JSON invalide : {exc}") from exc
    if not isinstance(valeur, dict):
        raise ExtractionError("la réponse n'est pas un objet JSON")
    return valeur


def _appeler(appel: AppelLLM, prompt: str, cle: str) -> list:
    """Un appel, une seule nouvelle tentative si le JSON est inexploitable."""
    derniere: Exception | None = None
    for _ in range(2):
        try:
            liste = _lire_json(appel(prompt)).get(cle)
        except ExtractionError as exc:
            derniere = exc
            continue
        if isinstance(liste, list):
            return liste
        derniere = ExtractionError(f"clé '{cle}' absente ou n'est pas une liste")
    raise ExtractionError(str(derniere))


# ---------------------------------------------------------------- étape 1 et 2
def extraire_candidats(articles: list[ArticleSource], appel: AppelLLM) -> ResultatExtraction:
    resultat = ResultatExtraction()
    for article in articles:
        prompt = PROMPT_EXTRACTION.format(article=article.libelle, texte=article.texte_brut)
        for brut in _appeler(appel, prompt, "obligations"):
            if not isinstance(brut, dict):
                continue
            candidat = Candidat(
                obligation=str(brut.get("obligation") or "").strip(),
                extrait=str(brut.get("extrait") or "").strip(),
                nature=str(brut.get("nature") or "").strip().lower(),
                code_source=article.code_source,
                article_numero=article.article_numero,
            )
            if not candidat.obligation:
                continue
            if not verifier_extrait(candidat.extrait, article.texte_brut):
                resultat.rejetees.append((candidat, "extrait introuvable dans l'article"))
            elif not nombres_coherents(candidat.obligation, [candidat.extrait]):
                resultat.rejetees.append((candidat, "nombre de la phrase absent de l'extrait"))
            elif candidat.nature != NATURE_OBLIGATOIRE:
                resultat.ecartees.append(candidat)
            else:
                resultat.obligatoires.append(candidat)
    return resultat


# --------------------------------------------------------------------- étape 3
def consolider(candidats: list[Candidat], appel: AppelLLM) -> list[dict]:
    """Obligations consolidées : `{obligation, sources: [{code_source,
    article_numero, extrait_source}]}`. Une seule source par article : s'il y en
    a plusieurs pour le même groupe, on garde l'extrait le plus long (la table
    impose une ligne par couple obligation × article)."""
    if not candidats:
        return []
    liste = "\n".join(
        f"{i}. [{c.code_source} {c.article_numero}] {c.obligation}" for i, c in enumerate(candidats)
    )
    brut_groupes = _appeler(appel, PROMPT_CONSOLIDATION.format(liste=liste), "groupes")

    groupes: list[tuple[str, list[int]]] = []
    utilises: set[int] = set()
    for g in brut_groupes:
        if not isinstance(g, dict) or not isinstance(g.get("indices"), list):
            continue
        indices = [
            i for i in g["indices"]
            if isinstance(i, int) and 0 <= i < len(candidats) and i not in utilises
        ]
        phrase = str(g.get("obligation") or "").strip()
        if indices and phrase:
            groupes.append((phrase, indices))
            utilises.update(indices)
    for i, c in enumerate(candidats):  # un oubli du modèle ne perd jamais une obligation
        if i not in utilises:
            groupes.append((c.obligation, [i]))

    resultat = []
    for phrase, indices in groupes:
        par_article: dict[tuple[str, str], Candidat] = {}
        for i in indices:
            c = candidats[i]
            cle = (c.code_source, c.article_numero)
            if cle not in par_article or len(c.extrait) > len(par_article[cle].extrait):
                par_article[cle] = c
        if not nombres_coherents(phrase, [candidats[i].extrait for i in indices]):
            # phrase de groupe douteuse : repli sur une phrase de candidat (déjà contrôlée)
            phrase = candidats[indices[0]].obligation
        resultat.append({
            "obligation": phrase,
            "sources": [
                {"code_source": cs, "article_numero": an, "extrait_source": c.extrait}
                for (cs, an), c in par_article.items()
            ],
        })
    return resultat
