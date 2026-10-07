/** L'intro se joue à chaque visite de la landing, sauf si l'utilisateur a
 * demandé de réduire les animations (accessibilité). */
export function shouldPlayIntro(): boolean {
  return !window.matchMedia("(prefers-reduced-motion: reduce)").matches
}
