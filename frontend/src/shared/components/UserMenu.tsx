import { useEffect, useRef, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { logout } from "../api/authApi"
import { getStoredRefreshToken, useAuth } from "../context/AuthContext"
import { useCurrentUser } from "../hooks/useCurrentUser"

interface UserMenuProps {
  roleLabel: string
  profileTo: string
}

/** Menu utilisateur de la top bar : avatar + nom, "Mon profil" et déconnexion
 * (auparavant en bas de la sidebar). */
export default function UserMenu({ roleLabel, profileTo }: UserMenuProps) {
  const { clearTokens } = useAuth()
  const navigate = useNavigate()
  const user = useCurrentUser()
  const [isOpen, setIsOpen] = useState(false)
  const [isSigningOut, setIsSigningOut] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!isOpen) return
    function handlePointerDown(event: MouseEvent) {
      if (!containerRef.current?.contains(event.target as Node)) setIsOpen(false)
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setIsOpen(false)
    }
    document.addEventListener("mousedown", handlePointerDown)
    document.addEventListener("keydown", handleKeyDown)
    return () => {
      document.removeEventListener("mousedown", handlePointerDown)
      document.removeEventListener("keydown", handleKeyDown)
    }
  }, [isOpen])

  async function handleSignOut() {
    setIsSigningOut(true)
    const refreshToken = getStoredRefreshToken()
    try {
      if (refreshToken) {
        await logout({ refresh_token: refreshToken })
      }
    } catch {
      // /auth/logout est idempotent côté backend (revoke_refresh_token ne lève
      // jamais si le token est déjà invalide/expiré) — même si l'appel réseau
      // échoue ici, on déconnecte quand même localement : laisser l'utilisateur
      // "connecté" dans ce cas serait pire.
    } finally {
      clearTokens()
      navigate("/login")
    }
  }

  const fullName = [user?.first_name, user?.last_name].filter(Boolean).join(" ")
  const initials =
    [user?.first_name, user?.last_name]
      .filter(Boolean)
      .map((part) => part![0].toUpperCase())
      .join("") || roleLabel[0].toUpperCase()

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((open) => !open)}
        className="flex items-center gap-2.5 rounded-lg py-1 pr-1 pl-1 hover:bg-mist-50"
      >
        <span className="flex h-9 w-9 items-center justify-center rounded-full bg-(--accent-tint) text-[13px] font-bold text-navy-900">
          {initials}
        </span>
        <span className="hidden flex-col items-start leading-tight sm:flex">
          {fullName && <span className="text-[13px] font-semibold text-navy-900">{fullName}</span>}
          <span className="text-xs text-navy-900/70">{roleLabel}</span>
        </span>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-3.5 w-3.5 text-navy-900/60" aria-hidden="true">
          <path strokeLinecap="round" strokeLinejoin="round" d="m19.5 8.25-7.5 7.5-7.5-7.5" />
        </svg>
      </button>

      {isOpen && (
        <div
          role="menu"
          className="absolute top-full right-0 z-30 mt-2 flex w-52 flex-col gap-0.5 rounded-xl border border-mist-100 bg-white p-1.5 shadow-[0_12px_32px_rgba(18,38,107,0.12)]"
        >
          <Link
            to={profileTo}
            role="menuitem"
            onClick={() => setIsOpen(false)}
            className="flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-[13px] font-medium text-navy-900 hover:bg-mist-50"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.7} className="h-4 w-4" aria-hidden="true">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M15.75 6a3.75 3.75 0 1 1-7.5 0 3.75 3.75 0 0 1 7.5 0ZM4.501 20.118a7.5 7.5 0 0 1 14.998 0A17.933 17.933 0 0 1 12 21.75c-2.676 0-5.216-.584-7.499-1.632Z"
              />
            </svg>
            Mon profil
          </Link>
          <button
            type="button"
            role="menuitem"
            onClick={handleSignOut}
            disabled={isSigningOut}
            className="flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.7} className="h-4 w-4" aria-hidden="true">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M8.25 9V5.25A2.25 2.25 0 0 1 10.5 3h6a2.25 2.25 0 0 1 2.25 2.25v13.5A2.25 2.25 0 0 1 16.5 21h-6a2.25 2.25 0 0 1-2.25-2.25V15M12 9l-3 3m0 0 3 3m-3-3h12.75"
              />
            </svg>
            {isSigningOut ? "Déconnexion..." : "Se déconnecter"}
          </button>
        </div>
      )}
    </div>
  )
}
