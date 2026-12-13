import { useCallback, useState } from "react"

const STORAGE_KEY = "wink.sidebar.collapsed"

function readStoredValue(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === "1"
  } catch {
    // Navigation privée / stockage bloqué : on retombe sur "ouverte".
    return false
  }
}

/**
 * État replié/déplié de la sidebar du dashboard, mémorisé par navigateur.
 * Simple confort d'affichage : si le stockage échoue, la sidebar marche
 * quand même, elle oublie juste le choix au rechargement.
 */
export function useSidebarCollapsed() {
  const [collapsed, setCollapsed] = useState<boolean>(readStoredValue)

  const toggle = useCallback(() => {
    setCollapsed((previous) => {
      const next = !previous
      try {
        localStorage.setItem(STORAGE_KEY, next ? "1" : "0")
      } catch {
        // ignoré volontairement (voir commentaire plus haut)
      }
      return next
    })
  }, [])

  return { collapsed, toggle }
}
