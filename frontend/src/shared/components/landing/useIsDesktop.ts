import { useSyncExternalStore } from "react"

const QUERY = "(min-width: 768px)"

function subscribe(onChange: () => void) {
  const media = window.matchMedia(QUERY)
  media.addEventListener("change", onChange)
  return () => media.removeEventListener("change", onChange)
}

/** Vrai à partir de 768px (breakpoint `md` de Tailwind). Sert à n'activer le
 * parallaxe qu'en mise en page multi-colonnes : empilées sur mobile, les cartes
 * décalées se chevaucheraient. */
export default function useIsDesktop(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(QUERY).matches,
    () => false,
  )
}
