"""Test manuel ponctuel — PAS un fichier du projet, a supprimer quand il ne sert plus.

Appelle, un par un, les diagnostics de conformite (EPIC-03) via l'API HTTP d'un
backend DEJA LANCE (meme chemin que les boutons du frontend : auth, routes,
services, agents, Groq, base) et affiche pour chacun le code HTTP, la duree et
la VRAIE erreur renvoyee par le backend (le frontend, lui, affiche un message
generique).

Diagnostics couverts (cle -> endpoint) :
  rgpd      POST /projects/{id}/rgpd/diagnostic                         (3.3.1)
  aipd      POST /projects/{id}/rgpd/aipd                               (3.3.4)
  ai_act    POST /projects/{id}/ai-act/diagnostic                       (3.3.12)
  sector    POST /projects/{id}/sector/detection, puis gap-analysis du
            secteur detecte (HealthTech : 1er chapitre ; FinTech)       (3.3.5/3.3.6)
  secnum    POST /projects/{id}/certification/secnumcloud/diagnostic    (3.3.11)

Usage (depuis wink/, backend lance dans un autre terminal) :
  python _manual_test_diagnostics_conformite.py <email>
  python _manual_test_diagnostics_conformite.py <email> --only rgpd,ai_act
  python _manual_test_diagnostics_conformite.py <email> --pause 75 --base http://127.0.0.1:8000

Le mot de passe est demande au clavier (jamais stocke). --pause = secondes
d'attente entre deux diagnostics pour laisser se vider la fenetre Groq de
8000 tokens/minute (palier gratuit) : sans pause, le 2e diagnostic echoue
a cause du 1er, pas a cause de son propre code.
"""
import argparse
import getpass
import json
import sys
import time
import urllib.error
import urllib.request

ORDRE = ["rgpd", "aipd", "ai_act", "sector", "secnum"]


def appel(base, methode, chemin, token=None, corps=None, timeout=600):
    url = base.rstrip("/") + chemin
    data = json.dumps(corps).encode("utf-8") if corps is not None else None
    req = urllib.request.Request(url, data=data, method=methode)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    debut = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            brut = r.read().decode("utf-8", "replace")
            return r.status, time.time() - debut, _json(brut)
    except urllib.error.HTTPError as e:
        brut = e.read().decode("utf-8", "replace")
        return e.code, time.time() - debut, _json(brut)
    except Exception as e:  # reseau, timeout...
        return 0, time.time() - debut, f"{type(e).__name__}: {e}"


def _json(texte):
    try:
        return json.loads(texte)
    except Exception:
        return texte


def erreur_lisible(corps):
    if isinstance(corps, dict) and "detail" in corps:
        d = corps["detail"]
        return d if isinstance(d, str) else json.dumps(d, ensure_ascii=False)
    return corps if isinstance(corps, str) else json.dumps(corps, ensure_ascii=False)


def resume_ok(corps):
    if isinstance(corps, list):
        return f"{len(corps)} element(s)"
    if isinstance(corps, dict):
        return "champs : " + ", ".join(list(corps.keys())[:8])
    return str(corps)[:120]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("email")
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--only", default=",".join(ORDRE))
    ap.add_argument("--pause", type=int, default=75)
    ap.add_argument("--project", default=None)
    args = ap.parse_args()
    voulus = [x.strip() for x in args.only.split(",") if x.strip()]

    mdp = getpass.getpass(f"Mot de passe de {args.email} : ")
    code, _, corps = appel(args.base, "POST", "/auth/login", corps={"email": args.email, "password": mdp})
    if code != 200 or not isinstance(corps, dict):
        print(f"ECHEC connexion ({code}) : {erreur_lisible(corps)}")
        sys.exit(1)
    token = corps.get("access_token") or corps.get("token")
    if not token:
        print("Connexion OK mais pas d'access_token dans la reponse :", list(corps.keys()))
        sys.exit(1)

    pid = args.project
    if pid is None:
        code, _, proj = appel(args.base, "GET", "/projects/me", token)
        if code != 200 or not isinstance(proj, dict) or "id" not in proj:
            print(f"Impossible de lire le projet ({code}) : {erreur_lisible(proj)}")
            sys.exit(1)
        pid = proj["id"]
    print(f"Projet : {pid}\n")

    resultats = []

    def lancer(nom, methode, chemin, corps=None):
        print(f"--> {nom} : {methode} {chemin}")
        code, duree, rep = appel(args.base, methode, chemin, token, corps)
        ok = 200 <= code < 300
        if ok:
            print(f"    OK {code} en {duree:.0f}s — {resume_ok(rep)}")
        else:
            print(f"    ECHEC {code} en {duree:.0f}s")
            print(f"    Erreur backend : {erreur_lisible(rep)[:900]}")
        resultats.append((nom, code, ok, duree))
        return ok, rep

    premier = True

    def pause():
        nonlocal premier
        if not premier:
            print(f"    (pause {args.pause}s : fenetre Groq 8000 tokens/min)")
            time.sleep(args.pause)
        premier = False

    base_p = f"/projects/{pid}"
    for cle in ORDRE:
        if cle not in voulus:
            continue
        pause()
        if cle == "rgpd":
            lancer("RGPD (3.3.1)", "POST", f"{base_p}/rgpd/diagnostic")
        elif cle == "aipd":
            lancer("AIPD (3.3.4)", "POST", f"{base_p}/rgpd/aipd")
        elif cle == "ai_act":
            lancer("AI Act (3.3.12)", "POST", f"{base_p}/ai-act/diagnostic")
        elif cle == "secnum":
            lancer("SecNumCloud (3.3.11)", "POST", f"{base_p}/certification/secnumcloud/diagnostic")
        elif cle == "sector":
            ok, det = lancer("Secteur : detection (3.3.5)", "POST", f"{base_p}/sector/detection")
            secteur = det.get("secteur_detecte") if ok and isinstance(det, dict) else None
            print(f"    secteur detecte : {secteur}")
            if secteur == "healthtech":
                code, _, liste = appel(args.base, "GET", f"{base_p}/sector/healthtech/gap-analysis", token)
                cles = [c.get("chapitre") or c.get("cle") for c in liste] if isinstance(liste, list) else []
                if cles:
                    pause()
                    lancer(f"HealthTech gap-analysis ({cles[0]})", "POST", f"{base_p}/sector/healthtech/gap-analysis/{cles[0]}")
                else:
                    print(f"    liste des chapitres illisible ({code}) : {str(liste)[:200]}")
            elif secteur == "fintech":
                pause()
                lancer("FinTech gap-analysis", "POST", f"{base_p}/sector/fintech/gap-analysis")
            else:
                print("    pas de gap-analysis a tester pour ce secteur.")

    print("\n==== RESUME ====")
    for nom, code, ok, duree in resultats:
        print(f"{'OK    ' if ok else 'ECHEC '} {code:>3}  {duree:>4.0f}s  {nom}")


if __name__ == "__main__":
    main()
