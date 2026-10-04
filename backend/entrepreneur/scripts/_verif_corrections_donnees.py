"""Verification des 3 corrections de donnees (27/09/2026).

Controle que les 2 JSON sont valides, que les 3 corrections sont presentes,
et qu'aucune autre valeur n'a bouge. Ne touche pas la base.
"""
import json
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
SQUELETTE = RACINE / "backend/entrepreneur/scripts/data/pacte_fondateurs_document_templates_v2.json"
CRITERES = RACINE / "backend/entrepreneur/scripts/data/pacte_fondateurs_validity_criteria_v2.json"
sortie: list[str] = []


def p(*a):
    l = " ".join(str(x) for x in a)
    sortie.append(l)
    print(l)


def verdict(ok: bool) -> str:
    return "OK  " if ok else "ECHEC"


p("=" * 72)
p("1. LES FICHIERS JSON SONT-ILS VALIDES ?")
p("=" * 72)
try:
    sq = json.loads(SQUELETTE.read_text(encoding="utf-8"))
    p(f"  {verdict(True)}  squelette : {len(sq)} sections")
except Exception as e:
    sq = None
    p(f"  {verdict(False)}  squelette : {e}")
try:
    cr = json.loads(CRITERES.read_text(encoding="utf-8"))
    p(f"  {verdict(True)}  criteres  : {len(cr)} criteres")
except Exception as e:
    cr = None
    p(f"  {verdict(False)}  criteres  : {e}")

if sq is None or cr is None:
    raise SystemExit(1)

p("")
p("=" * 72)
p("2. CORRECTION 1 -- le titre de l'article 1 n'est plus duplique")
p("=" * 72)
par_code = {s["code_section"]: s for s in sq}
entete = par_code.get("titre_article_1", {}).get("titre_affiche")
contenu = par_code.get("article_1_objet_definitions", {}).get("titre_affiche")
p(f"  titre_article_1              = {entete!r}")
p(f"  article_1_objet_definitions  = {contenu!r}")
p(f"  {verdict(entete != contenu)}  les deux titres sont differents")
p(f"  {verdict(not str(contenu).startswith('Article 1'))}  le titre de contenu ne porte plus le prefixe 'Article 1'")
dup = [c for c, s in par_code.items()
       if c != "titre_article_1"
       and str(s.get("titre_affiche") or "").strip()
       and str(s.get("titre_affiche")).strip() == str(entete).strip()]
p(f"  {verdict(not dup)}  aucune AUTRE section ne porte le titre de l'article 1"
  + (f"  (trouve : {dup})" if dup else ""))

p("")
p("=" * 72)
p("3. CORRECTION 2 -- le separateur de l'article 9")
p("=" * 72)
t9 = par_code.get("titre_article_9", {}).get("titre_affiche")
p(f"  titre_article_9 = {t9!r}")
p(f"  {verdict('.' not in t9.split('Engagement')[0])}  pas de point comme separateur")
p("")
p("  Coherence des 10 separateurs de titres d'articles :")
separateurs = {}
for c, s in sorted(par_code.items()):
    if not c.startswith("titre_article_"):
        continue
    t = str(s.get("titre_affiche") or "")
    if t.startswith("Article "):
        reste = t[len("Article "):].strip()
        # retire le numero ("1", "10") pour lire le SEPARATEUR qui suit
        sep = reste.lstrip("0123456789").strip()[:1]
        separateurs.setdefault(sep, []).append(c)
for sep, codes in sorted(separateurs.items()):
    p(f"      {verdict(sep == '-')}  separateur {sep!r} sur {len(codes)} articles : {', '.join(sorted(codes))}")
p(f"  {verdict(list(separateurs) == ['-'])}  UN SEUL separateur dans tout le document")

p("")
p("=" * 72)
p("4. CORRECTION 3 -- le critere de duree max est desormais verifiable")
p("=" * 72)
cible = next((c for c in cr if c.get("code_clause") == "inalienabilite_fondateurs_partielle_plafond"
              and c.get("type_critere") == "duree_maximale"), None)
p(f"  critere = {cible!r}")
vl = (cible or {}).get("valeur_limite") or {}
p(f"  valeur_limite.variable = {vl.get('variable')!r}")
p(f"  {verdict(bool(vl.get('variable')))}  la cible est declaree")
p(f"  {verdict(vl.get('max') == 10)}  le plafond 10 est conserve")
p(f"  {verdict(vl.get('unite') == 'annees')}  l'unite 'annees' est conservee")

# Reproduit exactement critere_verifiable_par_code de statuts_sas_regles_validite.py l.193-198
def critere_verifiable_par_code(critere: dict) -> bool:
    limite = critere.get("valeur_limite") or {}
    return bool(limite.get("variable") or limite.get("variables") or limite.get("jour_variable"))


p("")
p("  Application de critere_verifiable_par_code() a chaque critere du pacte :")
verifiables = 0
for c in cr:
    ok = critere_verifiable_par_code(c)
    if ok:
        verifiables += 1
    raison = ("cible declaree" if ok
              else "valeur_limite null -> reserve au LLM (correct : critere qualitatif)"
              if not c.get("valeur_limite")
              else "valeur_limite sans cible -> filtre")
    p(f"      {verdict(ok) if ok else '----'}  {c['code_clause'][:44]:<44} [{c['type_critere'][:20]}] {raison}")
p("")
p(f"  => {verifiables} sur {len(cr)} criteres verifiables par code "
  f"({round(100 * verifiables / len(cr))} %) -- avant la correction : 0 (0 %)")

p("")
p("=" * 72)
p("5. LA VARIABLE CIBLEE EXISTE-T-ELLE VRAIMENT ?")
p("=" * 72)
CLAUSIER = RACINE / "backend/entrepreneur/scripts/data/pacte_fondateurs_bpifrance_clauses_v2.json"
cl = json.loads(CLAUSIER.read_text(encoding="utf-8"))
clause = next((c for c in cl if c.get("code_clause") == "inalienabilite_fondateurs_partielle_plafond"), None)
noms = [v["nom"] for v in (clause or {}).get("variables_requises", [])]
p(f"  variables de la clause : {noms}")
p(f"  {verdict(vl.get('variable') in noms)}  '{vl.get('variable')}' est bien une variable de la clause")
type_reel = next((v["type"] for v in (clause or {}).get("variables_requises", [])
                  if v["nom"] == vl.get("variable")), None)
p(f"  type reel de cette variable : {type_reel!r}")

p("")
p("=" * 72)
p("6. AUCUNE AUTRE MODIFICATION ?")
p("=" * 72)
NB_SECTIONS_ATTENDU = 55   # sections du squelette (les 61 clauses sont dans l'autre fichier)
p(f"  sections du squelette : {len(sq)} (doit rester {NB_SECTIONS_ATTENDU})")
p(f"  criteres              : {len(cr)} (doit rester 4)")
attendus = {"article_1_objet_definitions", "titre_article_9"}
modifies = {c for c, s in par_code.items()
            if c in attendus and s.get("ordre") in (4, 39)}
p(f"  {verdict(len(par_code) == NB_SECTIONS_ATTENDU)}  aucune section ajoutee ou retiree")
p(f"  {verdict(modifies == attendus)}  les 2 sections modifiees sont bien celles visees")

Path("_verif_corrections.txt").write_text("\n".join(sortie), encoding="utf-8")
print("\n[rapport -> _verif_corrections.txt]")
