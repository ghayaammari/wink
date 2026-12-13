/** Libellés lisibles pour les groupes du JSON source (g0..g5, roadmap v2 —
 * `wink_roadmap_creation_juridique_v2.json`, clé `groupes`) — purement
 * présentationnel, aucune logique métier ici (voir "Plan d'action
 * pré-création : spécification", section 6). Partagé entre la vue accordéon
 * (GroupeNodes) et la vue parcours continu (RoadmapPathView) pour éviter de
 * dupliquer cette table dans les deux fichiers. Un id de groupe absent de
 * cette table s'affiche tel quel : en ajouter un côté JSON impose d'ajouter
 * sa ligne ici. */
export const GROUPE_LABELS: Record<string, string> = {
  g0_cadrage_societe: "Cadrer la société",
  g1_associes_dirigeants: "Associés et dirigeants",
  g2_statuts_capital: "Statuts, capital et pacte",
  g3_pieces_dossier: "Pièces du dossier",
  g4_immatriculation: "Immatriculation",
  g5_apres_immatriculation: "Après l'immatriculation",
}
