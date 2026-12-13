/**
 * Service 1.1.17 — constantes d'affichage de la page « Analyse du document ».
 * Un seul endroit pour les libellés partagés par les composants de ce dossier.
 */
import type { AuditFamille, AuditGravite } from "../../api/documentAuditApi"

/**
 * Où mène un « Voir dans le document ». `cible` EST un `code_section` du gabarit : la page de
 * rédaction s'en sert déjà pour rouvrir la section à corriger (StatutsSasPage.tsx, `handleCorriger`).
 * Un type sans écran de rédaction n'a pas de lien : mieux vaut pas de bouton qu'un bouton mort.
 */
/**
 * Bouton « Voir dans le document » MASQUÉ le 2026-10-06 : il ouvrait l'écran de rédaction (pas le
 * document), ne marchait qu'avec une session de rédaction ouverte et pouvait rouvrir une section
 * validée. Le code est conservé : remettre à `true` le réaffiche partout. Remplacement envisagé :
 * un tiroir avec l'extrait analysé (voir claude/perspectives-audit-voir-dans-le-document.md).
 */
export const AFFICHER_VOIR_DANS_LE_DOCUMENT = false

export const REDACTION_ROUTE: Record<string, string> = {
  statuts: "/entrepreneur/mon-projet/statuts",
  pacte_fondateurs: "/entrepreneur/mon-projet/pacte-fondateurs-v2",
}

export const DOCUMENT_TITRE: Record<string, string> = {
  statuts: "Analyse de vos statuts",
  pacte_fondateurs: "Analyse de votre pacte de fondateurs",
}

export const GRAVITE_STYLE: Record<AuditGravite, string> = {
  bloquant: "bg-red-50 text-red-700 border-red-200",
  important: "bg-amber-50 text-amber-800 border-amber-300",
  mineur: "bg-gray-50 text-gray-600 border-gray-200",
}

export const GRAVITE_LABEL: Record<AuditGravite, string> = {
  bloquant: "Bloquant",
  important: "Important",
  mineur: "Mineur",
}

/** Les graves d'abord : c'est l'ordre de lecture d'un humain. */
export const ORDRE_GRAVITE: AuditGravite[] = ["bloquant", "important", "mineur"]

/** Le document contre lui-même, contre le projet, contre la loi. */
export const ORDRE_FAMILLE: AuditFamille[] = ["INT", "OBS", "LEG"]

export const FAMILLE_LABEL: Record<AuditFamille, string> = {
  INT: "Cohérence du document",
  OBS: "Écarts avec votre projet",
  LEG: "Obligations légales",
}

export const FAMILLE_AIDE: Record<AuditFamille, string> = {
  INT: "Ce que le document dit, comparé à lui-même.",
  OBS: "Ce que le document dit, comparé aux informations de votre projet.",
  LEG: "Nous avons cherché dans votre document les mentions que la loi impose. Une mention non retrouvée n'est pas forcément une erreur : vérifiez-la dans votre document.",
}

/** La phrase de la tuile du résumé : ce que le lecteur doit comprendre en un coup d'œil. */
export function familleResume(famille: AuditFamille, n: number): string {
  if (famille === "INT") return "Le document se contredit"
  if (famille === "OBS") return "Différent de votre projet"
  return n > 1 ? "Mentions légales non retrouvées" : "Mention légale non retrouvée"
}

export function idSection(famille: AuditFamille): string {
  return `audit-${famille}`
}

/** Fiabilité en mots simples. Règle 3 de la spec : la confiance reste toujours visible. */
export const CONFIANCE_LABEL: Record<string, string> = {
  haute: "fiabilité élevée",
  moyenne: "fiabilité moyenne",
  faible: "fiabilité faible",
}

export function defiler(id: string): void {
  document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" })
}
