"""Client EUR-Lex pour le MDR (règlement UE 2017/745, dispositifs médicaux) —
communique en HTTP simple (pas d'auth, page HTML publique), rien d'autre
(aucune notion de legal_texts, aucun LLM) — même séparation que
legifrance_client.py.

DUPLIQUÉ depuis scrapers/eu_ai_act/eu_ai_act_client.py plutôt que factorisé
dans un client EUR-Lex partagé — décision explicite (19/09/2026) : la logique
de parsing est identique (même moteur EUR-Lex, même structure `eli-subdivision`
par article), mais factoriser maintenant reviendrait à toucher le scraper
AI Act déjà validé en production pour un bénéfice qui ne se justifie qu'à
partir d'un 3ème texte EUR-Lex. Dette technique assumée et documentée : si un
3ème texte EUR-Lex apparaît, factoriser à ce moment-là dans scrapers/shared/
plutôt que dupliquer une 3ème fois.

Contrairement à eu_ai_act_client.py, la structure HTML ci-dessous n'a PAS
encore été vérifiée par un vrai appel sur la page MDR (CELEX 32017R0745) au
moment de l'écriture (19/09/2026) — seule l'hypothèse que EUR-Lex utilise le
même moteur de rendu HTML pour tous ses textes consolidés (vérifié pour l'AI
Act) justifie de réutiliser ce parsing tel quel. Si fetch_articles_in_text()
renvoie 0 article sur la page MDR, vérifier ici en premier la structure réelle
de la page (peut différer légèrement d'un règlement à l'autre).
"""
import re
import time
import unicodedata

import requests
from bs4 import BeautifulSoup

_ARTICLE_ID_RE = re.compile(r"^art_\d+[a-zA-Z]*$")

# CORRECTIF du 26/09/2026 — le client traitait le HTTP 202 d'EUR-Lex comme une
# erreur fatale (`if response.status_code != 200: raise`), alors que 202 est un
# statut de SUCCES (2xx) qu'EUR-Lex utilise pour un DEFI ANTI-ROBOT : le corps
# de la reponse contient litteralement "JavaScript is disabled / In order to
# continue, we need to verify that you're not a robot".
#
# Constate sur la collecte de conformite : les deux appels du 26/09 ont echoue
# en 0.2 s et 0.3 s sur "Echec HTTP 202". Le meme appel reussit 120 s plus
# tard (HTTP 200, 1 764 270 caracteres, 233 blocs eli-subdivision) avec des
# headers IDENTIQUES — ce n'est donc PAS un probleme de headers : 5
# combinaisons testees (UA court, UA Chrome complet, Accept,
# Accept-Language, et les quatre cumuleses), toutes en 202. C'est un
# cooldown : la 1re requete apres une periode d'inaction passe, les
# suivantes declenchent le defi, qui dure ~2 minutes.
#
# Traitement : 202 = "reessaie apres cooldown", exactement comme un 429.
# 3 tentatives, delais progressifs 130 s puis 180 s (au-dessus du seuil
# mesure de ~120 s). Au-dela, l'erreur levee DIT qu'il s'agit du defi
# anti-robot, ce que l'ancien message ("Echec HTTP 202") ne disait pas.
#
# C'est tres probablement pour cela que la structure HTML de cette page
# n'a jamais pu etre verifiee par un vrai appel (voir docstring module) : le
# developpement s'est fait sur une 1re requete qui passait, la 2e prenait
# le defi.
#
# Pas de factorisation avec eu_ai_act_client.py : la decision de duplicer
# (19/09/2026, docstring de module) impose de factoriser dans
# scrapers/shared/ au 3e client EUR-Lex, pas avant.
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
}
_MAX_TENTATIVES = 3
_DELAIS_202 = (130, 180)  # secondes ; _DELAIS_202[i] apres la tentative i

_MARQUE_DEFI = "verify that you're not a robot"


class EurLexClientError(Exception):
    """Échec de récupération ou de parsing de la page EUR-Lex."""


def _normaliser_texte(texte: str) -> str:
    texte = unicodedata.normalize("NFKC", texte).replace("\xa0", " ")
    return re.sub(r"\s+", " ", texte).strip()


def _normaliser_numero(texte_brut_numero: str) -> str:
    """"Article 5" -> "5", "Article 4 bis" -> "4 bis"."""
    texte = _normaliser_texte(texte_brut_numero)
    return re.sub(r"^Article\s*", "", texte, flags=re.IGNORECASE).strip()


def _extraire_articles(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    articles: list[dict] = []
    for div in soup.find_all("div", class_="eli-subdivision", id=_ARTICLE_ID_RE):
        numero_tag = div.find("p", class_="title-article-norm")
        numero = _normaliser_numero(numero_tag.get_text(separator=" ")) if numero_tag else div.get("id")
        if numero_tag is not None:
            numero_tag.decompose()

        titre = ""
        titre_div = div.find("div", class_="eli-title")
        if titre_div is not None:
            titre_p = titre_div.find("p", class_="stitle-article-norm")
            if titre_p is not None:
                titre = _normaliser_texte(titre_p.get_text(separator=" "))
            titre_div.decompose()

        corps = _normaliser_texte(div.get_text(separator=" "))
        texte_brut = f"{titre}\n\n{corps}" if titre else corps
        articles.append({"article_numero": numero, "texte_brut": texte_brut})
    return articles


def _est_defi_anti_robot(corps: str) -> bool:
    """Le corps du 202 d'EUR-Lex est une page de defi, pas un texte vide : on
    peut le reconnaitre et le dire dans le message d'erreur, ce qui evite de
    croire a une URL erronee."""
    return _MARQUE_DEFI in corps


def fetch_articles_in_text(source_url: str, *, timeout: int = 60) -> list[dict]:
    """Récupère et découpe en articles la page EUR-Lex à `source_url` — un seul
    appel HTTP réussi, tout le découpage se fait localement (voir docstring
    module : pas d'endpoint par article comme Légifrance).

    Le nombre d'appels HTTP réels peut dépasser 1 : EUR-Lex répond 202 avec un
    defi anti-robot tant que son cooldown n'est pas écoulé, on attend et on
    réessaie (voir les constantes et le commentaire en tête de module)."""
    response = None
    for tentative in range(_MAX_TENTATIVES):
        try:
            response = requests.get(source_url, timeout=timeout, headers=_HEADERS)
        except requests.RequestException as exc:
            raise EurLexClientError(f"Échec de la requête vers {source_url} : {exc}") from exc

        if response.status_code == 200:
            break

        if response.status_code == 202:
            if tentative == _MAX_TENTATIVES - 1:
                raise EurLexClientError(
                    f"EUR-Lex a présenté son défi anti-robot {_MAX_TENTATIVES} fois de suite sur "
                    f"{source_url} (HTTP 202, total {_DELAIS_202[-1]} s d'attente cumulée). "
                    "Ce n'est pas une erreur de code ni une URL invalide : l'IP est temporairement "
                    "challengée. Rélance la collecte plus tard, ou depuis une autre IP."
                )
            attente = _DELAIS_202[tentative]
            print(
                f"      [EUR-Lex] défi anti-robot (HTTP 202) — attente {attente} s avant de "
                f"réessayer ({tentative + 1}/{_MAX_TENTATIVES - 1})…"
            )
            time.sleep(attente)
            continue

        raise EurLexClientError(f"Échec HTTP {response.status_code} sur {source_url}")

    if response is None or response.status_code != 200:
        raise EurLexClientError(f"Échec HTTP sur {source_url}")

    if _est_defi_anti_robot(response.text):
        raise EurLexClientError(
            f"Réponse HTTP 200 sur {source_url} mais corps de défi anti-robot détecté "
            "— EUR-Lex a renvoyé la page de vérification, pas le texte du règlement."
        )

    articles = _extraire_articles(response.text)
    if not articles:
        raise EurLexClientError(
            f"Aucun article trouvé sur {source_url} — la structure HTML d'EUR-Lex a peut-être changé, "
            "voir docstring du module."
        )
    return articles
