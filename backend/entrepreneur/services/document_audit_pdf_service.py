"""Export PDF du rapport d'analyse d'un document — service 1.1.17, Section 5.4.

## Le PDF n'est pas un format séparé

Spec 5.4 : « même structure exactement, juste un autre rendu ». Ce fichier consomme donc le
MÊME objet que l'écran (`AuditRead`, tel que l'API le sert) : aucune donnée à préparer pour lui,
aucune seconde responsabilité pour l'orchestrateur. Pure mise en forme déterministe, aucun
appel LLM ni accès base (même principe que `compliance_report_service.py`).

Même ordre que la page « Analyse du document » : titre, résumé (N points, partie par famille,
analyse partielle), sections par famille (tableau d'écarts OBS, passages en conflit INT-3, cartes),
puis « Les limites de cette analyse » et la liste des vérifications. Les phrases viennent
de l'API (`que_faire`, `pourquoi_demande`, `a_confirmer`, `limite`, `preuves`) : une seule copie.
Aucun code technique (C-xx) ni durée n'est imprimé.

## Ce que le PDF doit garder de l'écran, même imprimé

- Aucun verdict : des compteurs, des anomalies nommées. Jamais « conforme ».
- Les limites et la liste des vérifications sont imprimées : un PDF sorti de son contexte est lu
  sans l'écran, donc c'est lui qui doit empêcher le faux silence.
- Fiabilité de chaque constat, en mots (règle 3 de la spec).
- Une anomalie signalée comme n'étant pas une erreur reste imprimée, marquée.
- La piste de correction est imprimée en entier (rien à replier sur papier), avec la mention
  qu'elle n'est qu'une suggestion.

## Dette assumée

Le regroupement par endroit (`_grouper_par_cible`) et les libellés de famille refont ceux du
front (`auditGroupes.ts`, `auditConstantes.ts`) : deux copies à garder alignées tant que le
regroupement n'est pas fait côté serveur.
"""
from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.entrepreneur.schemas.document_audit_schemas import AnomalieRead, AuditRead

# Mêmes libellés et mêmes ordres que `DocumentAuditPanel.tsx`.
ORDRE_FAMILLE = ("INT", "OBS", "LEG")
FAMILLE_LABEL = {
    "INT": "Cohérence du document",
    "OBS": "Écarts avec votre projet",
    "LEG": "Obligations légales",
}
FAMILLE_AIDE = {
    "INT": "Ce que le document dit, comparé à lui-même.",
    "OBS": "Ce que le document dit, comparé aux informations de votre projet.",
    "LEG": (
        "Nous avons cherché dans votre document les mentions que la loi impose. Les points ci-dessous "
        "n'ont pas été retrouvés dans le texte. Un point listé n'est pas forcément une erreur : "
        "vérifiez-le dans votre document."
    ),
}
ORDRE_GRAVITE = ("bloquant", "important", "mineur")
GRAVITE_LABEL = {"bloquant": "Bloquant", "important": "Important", "mineur": "Mineur"}
GRAVITE_COULEUR = {"bloquant": "#B91C1C", "important": "#B45309", "mineur": "#4B5563"}
DOCUMENT_LABEL = {"statuts": "Statuts", "pacte_fondateurs": "Pacte de fondateurs"}
STATUT_RAPPORT_LABEL = {
    "termine": "terminée",
    "partiel": "partielle (voir « Ce que ce rapport ne couvre pas »)",
    "echec": "non réalisée",
    "en_cours": "en cours",
}
DOCUMENT_TITRE = {"statuts": "Analyse de vos statuts", "pacte_fondateurs": "Analyse de votre pacte de fondateurs"}
CONFIANCE_LABEL = {"haute": "fiabilité élevée", "moyenne": "fiabilité moyenne", "faible": "fiabilité faible"}
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")

_INDIGO = colors.HexColor("#4f46e5")
_GRIS_BORD = colors.HexColor("#e5e7eb")


def _t(texte: str | None) -> str:
    """Texte -> XML reportlab sûr. `escape` d'abord (un `&` ou `<` du document casserait le rendu).
    Helvetica (polices intégrées) ne sait écrire que le jeu cp1252 : un caractère hors de ce jeu
    (ex. `→`) serait imprimé en carré noir, donc remplacé par `?` plutôt que de défigurer la page."""
    if not texte:
        return ""
    sur = texte.encode("cp1252", errors="replace").decode("cp1252")
    return escape(sur).replace("\n", "<br/>")


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    corps = ParagraphStyle("Corps", parent=base["BodyText"], fontSize=9.5, leading=13, spaceAfter=3)
    return {
        "titre": ParagraphStyle("Titre", parent=base["Title"], fontSize=17, spaceAfter=4, alignment=0),
        "meta": ParagraphStyle("Meta", parent=corps, textColor=colors.HexColor("#6b7280")),
        "famille": ParagraphStyle(
            "Famille", parent=base["Heading2"], fontSize=13, spaceBefore=16, spaceAfter=2, keepWithNext=1
        ),
        "aide": ParagraphStyle("Aide", parent=corps, textColor=colors.HexColor("#6b7280"), keepWithNext=1),
        "groupe": ParagraphStyle(
            "Groupe", parent=corps, fontName="Helvetica-Bold", fontSize=10.5, spaceBefore=8,
            backColor=colors.HexColor("#f3f4f6"), borderPadding=(3, 4, 3, 4), keepWithNext=1,
        ),
        "titre_anomalie": ParagraphStyle("TitreAnomalie", parent=corps, fontSize=10, spaceBefore=6, keepWithNext=1),
        "corps": corps,
        "petit": ParagraphStyle("Petit", parent=corps, fontSize=8.5, leading=11, textColor=colors.HexColor("#4b5563")),
        "retrait": ParagraphStyle("Retrait", parent=corps, leftIndent=10),
        "bandeau": ParagraphStyle(
            "Bandeau", parent=corps, backColor=colors.HexColor("#fffbeb"), borderColor=colors.HexColor("#fcd34d"),
            borderWidth=0.5, borderPadding=(4, 5, 4, 5), spaceBefore=6, spaceAfter=8,
        ),
        "resume": ParagraphStyle("Resume", parent=corps, fontSize=14, leading=18, spaceBefore=8),
        "section": ParagraphStyle("Section", parent=base["Heading3"], fontSize=11, spaceBefore=12, spaceAfter=4, keepWithNext=1),
    }


# ----------------------------------------------------------------------- regroupement


def _rang_gravite(anomalie: AnomalieRead) -> int:
    return ORDRE_GRAVITE.index(anomalie.gravite) if anomalie.gravite in ORDRE_GRAVITE else len(ORDRE_GRAVITE)


def _est_ecart(a: AnomalieRead) -> bool:
    """Même règle que l'écran : OBS avec les DEUX valeurs. Sans valeur du projet, ce n'est pas un écart
    comparable en deux colonnes (une cellule vide ferait croire à une valeur manquante)."""
    return a.famille == "OBS" and bool(a.valeur_actuelle) and bool(a.valeur_vivante)


def _grouper_par_cible(anomalies: list[AnomalieRead]) -> list[tuple[str, list[AnomalieRead]]]:
    """Par endroit du document, le groupe le plus grave d'abord, puis par libellé. Dans un groupe, les
    anomalies sont triées par gravité."""
    groupes: dict[str, list[AnomalieRead]] = {}
    libelles: dict[str, str] = {}
    for a in anomalies:
        cle = a.cible or "(sans cible)"
        groupes.setdefault(cle, []).append(a)
        # Pas de cible = anomalie sur l'ensemble du document (ex. mention absente) : un libellé lisible.
        libelles.setdefault(cle, a.cible_libelle or (cle if a.cible else "Ensemble du document"))

    def pire(cle: str) -> int:
        return min(_rang_gravite(a) for a in groupes[cle])

    ordre = sorted(groupes, key=lambda c: (pire(c), libelles[c].lower()))
    return [(libelles[c], sorted(groupes[c], key=_rang_gravite)) for c in ordre]


def _date_longue(dt) -> str:
    return f"{dt.day} {MOIS[dt.month - 1]} {dt.year} à {dt.strftime('%H:%M')}"


def _limites(rapport: AuditRead) -> list:
    """Les contrôles qui n'ont pas tout couvert : `limite` (phrase simple), jamais `detail` (technique)."""
    return [p for p in rapport.perimetre if p.limite]


# ------------------------------------------------------------------------- les blocs


def _entete(rapport: AuditRead, st: dict) -> list:
    titre = DOCUMENT_TITRE.get(rapport.document_type, "Analyse du document")
    lignes = [
        Paragraph(_t(titre), st["titre"]),
    ]
    if rapport.document_nom:
        lignes.append(Paragraph(f"Document : {_t(rapport.document_nom)}", st["meta"]))
    lignes.append(Paragraph(f"Analysé le {_t(_date_longue(rapport.analyse_le))}", st["meta"]))
    n = len(rapport.anomalies)
    if n:
        lignes.append(Paragraph(f"<b>{n} point{'s' if n > 1 else ''} à vérifier</b>", st["resume"]))
        lignes.append(Paragraph(
            "Ces points viennent d'une analyse automatique. Ils ne disent pas que votre document est faux : "
            "ils vous indiquent où regarder.", st["corps"],
        ))
        morceaux = []
        for famille in ORDRE_FAMILLE:
            k = sum(1 for a in rapport.anomalies if a.famille == famille)
            if k:
                morceaux.append(f"{FAMILLE_LABEL[famille]} : {k}")
        lignes.append(Paragraph(_t(" · ".join(morceaux)), st["petit"]))
    nb = len(_limites(rapport))
    non_effectuees = len(rapport.controles_non_effectues)
    if nb and non_effectuees:
        lignes.append(Paragraph(
            f"<b>L'analyse est partielle.</b> {non_effectuees} vérification{'s' if non_effectuees > 1 else ''} "
            f"n'{'ont' if non_effectuees > 1 else 'a'} pas pu être faite{'s' if non_effectuees > 1 else ''} "
            "(voir « Les limites de cette analyse »).", st["bandeau"],
        ))
    elif nb:
        lignes.append(Paragraph(
            f"<b>L'analyse est terminée.</b> {nb} vérification{'s' if nb > 1 else ''} "
            f"{'ont' if nb > 1 else 'a'} des limites : elle{'s' if nb > 1 else ''} "
            f"ne couvre{'nt' if nb > 1 else ''} pas tout le document "
            "(voir « Les limites de cette analyse »).", st["bandeau"],
        ))
    return lignes


def _resultat_perimetre(entree) -> str:
    if entree.statut == "non_effectue":
        return "non effectuée"
    if entree.statut == "avec_anomalies":
        return f"{entree.nb_anomalies} point{'s' if entree.nb_anomalies > 1 else ''}"
    if entree.limite:
        return "limitée"
    return "rien trouvé"


def _perimetre(rapport: AuditRead, st: dict) -> list:
    """Ce qui n'a pas pu être vérifié, puis la liste des vérifications. Affichée même quand tout va
    bien : c'est elle qui distingue « rien trouvé » de « n'a pas pu regarder »."""
    if not rapport.perimetre:
        return []
    blocs: list = []
    limites = _limites(rapport)
    if limites:
        blocs.append(Paragraph("Les limites de cette analyse", st["section"]))
        blocs.append(Paragraph(
            "À garder en tête : l'absence d'un point ne veut pas dire que cette partie est correcte.", st["petit"]
        ))
        if rapport.message_statut:
            blocs.append(Paragraph(_t(rapport.message_statut), st["corps"]))
        for p in limites:
            blocs.append(Paragraph(f"<b>{_t(p.libelle)}.</b> {_t(p.limite)}", st["corps"]))
    n = len(rapport.perimetre)
    blocs.append(Paragraph(f"Ce qui a été vérifié ({n} vérification{'s' if n > 1 else ''})", st["section"]))
    lignes = [["Vérification", "Résultat"]]
    for e in rapport.perimetre:
        lignes.append([Paragraph(_t(e.libelle), st["petit"]), Paragraph(_t(_resultat_perimetre(e)), st["petit"])])
    table = Table(lignes, colWidths=[11 * cm, 6 * cm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), _INDIGO),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, 0), 8.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.5, _GRIS_BORD),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f9fafb")]),
    ]))
    blocs.append(table)
    return blocs


def _fiabilite(a: AnomalieRead) -> str:
    confiance = CONFIANCE_LABEL.get(a.confiance, a.confiance)
    if a.a_confirmer:
        return f"À confirmer par vous — détecté par une analyse automatique ({confiance})"
    return f"Vérifié automatiquement par comparaison ({confiance})"


def _titre(a: AnomalieRead, st: dict) -> Paragraph:
    couleur = GRAVITE_COULEUR.get(a.gravite, "#4B5563")
    return Paragraph(
        f"<font color='{couleur}'><b>{_t(GRAVITE_LABEL.get(a.gravite, a.gravite)).upper()}</b></font> "
        f"<b>{_t(a.message_court)}</b>",
        st["titre_anomalie"],
    )


def _actions(a: AnomalieRead, st: dict, avec_que_faire: bool = True) -> list:
    """Pourquoi / que faire / pistes, dans le même ordre que l'écran."""
    blocs = []
    if a.pourquoi_demande:
        blocs.append(Paragraph(f"<b>Pourquoi c'est demandé :</b> {_t(a.pourquoi_demande)}", st["corps"]))
    elif a.base_legale:
        blocs.append(Paragraph(f"<b>Base légale :</b> {_t(a.base_legale)}", st["corps"]))
    if avec_que_faire and a.que_faire:
        blocs.append(Paragraph(f"<b>Que faire :</b> {_t(a.que_faire)}", st["corps"]))
    if a.explication:
        blocs.append(Paragraph(f"<b>Pourquoi c'est un problème :</b> {_t(a.explication)}", st["corps"]))
    proposition = a.correction_proposee or a.reformulation_proposee
    if a.regle_resolution or proposition:
        morceaux = [m for m in (a.regle_resolution, proposition) if m]
        blocs.append(Paragraph(f"<b>Piste de correction :</b> {_t(' '.join(morceaux))}", st["corps"]))
        blocs.append(Paragraph("<i>Simple suggestion : rien n'est modifié dans votre document.</i>", st["petit"]))
    return blocs


def _pied_anomalie(a: AnomalieRead, st: dict) -> list:
    blocs = [Paragraph(_t(_fiabilite(a)), st["petit"])]
    if a.statut == "signalee_fausse":
        motif = f" « {_t(a.signalee_fausse_motif)} »" if a.signalee_fausse_motif else ""
        blocs.append(Paragraph(f"<b>Signalée comme n'étant pas une erreur par l'utilisateur.</b>{motif}", st["petit"]))
    return blocs


def _anomalie(a: AnomalieRead, st: dict, avec_lieu: bool) -> list:
    blocs = [_titre(a, st)]
    if a.preuves:
        # Les passages en conflit : le texte d'abord, comme à l'écran (message remplacé par les preuves).
        for p in a.preuves:
            citation = f" {_t(p.citation)}" if p.citation else ""
            blocs.append(Paragraph(f"<b>{_t(p.libelle)}</b>{citation}", st["retrait"]))
        for note in a.notes_restantes or []:
            blocs.append(Paragraph(f"• {_t(note)}", st["petit"]))
    else:
        if avec_lieu and a.cible:
            blocs.append(Paragraph(_t(a.cible_libelle or a.cible), st["petit"]))
        blocs.append(Paragraph(_t(a.message), st["corps"]))
        if a.valeur_actuelle:
            blocs.append(Paragraph(f"<b>Dans le document :</b> {_t(a.valeur_actuelle)}", st["retrait"]))
        if a.valeur_vivante:
            blocs.append(Paragraph(f"<b>Dans votre projet :</b> {_t(a.valeur_vivante)}", st["retrait"]))
        for note in a.notes or []:
            blocs.append(Paragraph(f"• {_t(note)}", st["petit"]))
    if a.incertitude:
        blocs.append(Paragraph(f"<i>{_t(a.incertitude)}</i>", st["petit"]))
    blocs.extend(_actions(a, st))
    blocs.extend(_pied_anomalie(a, st))
    return blocs


def _tableau_ecarts(ecarts: list[AnomalieRead], st: dict) -> list:
    """OBS : une ligne par information, deux colonnes à comparer. « Que faire » une seule fois."""
    lignes = [["Information", "Dans le document", "Dans votre projet"]]
    for a in ecarts:
        lieu = f"<br/><font size=7 color='#6b7280'>{_t(a.cible_libelle)}</font>" if a.cible_libelle else ""
        lignes.append([
            Paragraph(f"<b>{_t(a.message_court)}</b>{lieu}", st["petit"]),
            Paragraph(_t(a.valeur_actuelle), st["petit"]),
            Paragraph(f"<b>{_t(a.valeur_vivante)}</b>", st["petit"]),
        ])
    table = Table(lignes, colWidths=[7 * cm, 5 * cm, 5 * cm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), _INDIGO),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, 0), 8.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.5, _GRIS_BORD),
    ]))
    blocs: list = [Spacer(1, 3), table]
    que_faire = next((a.que_faire for a in ecarts if a.que_faire), None)
    if que_faire:
        blocs.append(Paragraph(f"<b>Que faire :</b> {_t(que_faire)}", st["corps"]))
    for a in ecarts:
        detail = [*_actions(a, st, avec_que_faire=False), *_pied_anomalie(a, st)]
        if detail:
            blocs.append(Paragraph(f"<b>{_t(a.message_court)}</b>", st["petit"]))
            blocs.extend(detail)
    return blocs


def _aucune_anomalie(rapport: AuditRead, st: dict) -> list:
    """« Aucun point signalé » n'est jamais « conforme »."""
    if rapport.controles_non_effectues:
        suite = f"{len(rapport.controles_non_effectues)} vérification(s) n'ont pas pu être faites."
    elif _limites(rapport):
        suite = "certaines vérifications ont des limites (voir les limites)."
    else:
        suite = "seulement que les vérifications effectuées n'ont rien trouvé."
    return [
        Paragraph("Aucun point signalé.", st["section"]),
        Paragraph(f"Cela ne veut pas dire que le document est conforme : {_t(suite)}", st["corps"]),
    ]


def _sections(rapport: AuditRead, st: dict) -> list:
    if not rapport.anomalies:
        return _aucune_anomalie(rapport, st)
    story = []
    for famille in ORDRE_FAMILLE:
        deja = [a for a in rapport.anomalies if a.famille == famille]
        if not deja:  # une famille vide n'est pas imprimée : « rien ici » serait un verdict
            continue
        n = len(deja)
        story.append(Paragraph(f"{FAMILLE_LABEL[famille]} — {n} point{'s' if n > 1 else ''}", st["famille"]))
        story.append(Paragraph(FAMILLE_AIDE[famille], st["aide"]))
        ecarts = sorted((a for a in deja if _est_ecart(a)), key=_rang_gravite)
        if ecarts:
            story.extend(_tableau_ecarts(ecarts, st))
        for libelle, anomalies in _grouper_par_cible([a for a in deja if not _est_ecart(a)]):
            # Un en-tête d'endroit seulement s'il regroupe PLUSIEURS anomalies (comme l'écran).
            if len(anomalies) > 1:
                story.append(Paragraph(f"{_t(libelle)} · {len(anomalies)} points", st["groupe"]))
            for a in anomalies:
                story.extend(_anomalie(a, st, avec_lieu=len(anomalies) == 1))
    return story


def _pied(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#9ca3af"))
    canvas.drawString(1.8 * cm, 1.1 * cm, "Analyse automatique — ne remplace pas un conseil juridique")
    canvas.drawRightString(A4[0] - 1.8 * cm, 1.1 * cm, f"Page {doc.page}")
    canvas.restoreState()


def build_audit_report_pdf(rapport: AuditRead) -> bytes:
    """Le rapport d'analyse en PDF A4. Même structure que la page (spec 5.4). Refuse un rapport
    `en_cours` : l'imprimer serait présenter un rapport incomplet comme un rapport."""
    if rapport.statut == "en_cours":
        raise ValueError("Le rapport est en cours : il ne peut pas être exporté.")
    st = _styles()
    tampon = BytesIO()
    doc = SimpleDocTemplate(
        tampon, pagesize=A4, topMargin=1.8 * cm, bottomMargin=2 * cm, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
        title="Analyse du document", author="Wink",
    )
    story = [*_entete(rapport, st), Spacer(1, 4), *_sections(rapport, st), *_perimetre(rapport, st)]
    doc.build(story, onFirstPage=_pied, onLaterPages=_pied)
    return tampon.getvalue()
