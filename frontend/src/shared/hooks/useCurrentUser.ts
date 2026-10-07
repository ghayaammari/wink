import { useEffect, useState } from "react"
import { getCurrentUser, type UserRead } from "../api/authApi"
import { useAuth } from "../context/AuthContext"

/** Utilisateur connecté (GET /auth/me), pour l'affichage uniquement (nom,
 * initiales). `null` tant que la requête n'a pas abouti ou si elle échoue :
 * l'appelant doit prévoir un affichage de repli, ce hook ne bloque jamais l'UI. */
export function useCurrentUser(): UserRead | null {
  const { accessToken } = useAuth()
  const [user, setUser] = useState<UserRead | null>(null)

  useEffect(() => {
    if (!accessToken) return
    let cancelled = false
    getCurrentUser(accessToken)
      .then((u) => {
        if (!cancelled) setUser(u)
      })
      .catch(() => {
        // Échec silencieux voulu : le nom est cosmétique, un échec ici ne doit
        // pas casser le dashboard (une vraie session expirée est gérée ailleurs).
      })
    return () => {
      cancelled = true
    }
  }, [accessToken])

  return user
}
