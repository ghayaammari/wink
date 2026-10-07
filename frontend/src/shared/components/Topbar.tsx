import type { ReactNode } from "react"
import UserMenu from "./UserMenu"

interface TopbarProps {
  title: string
  roleLabel: string
  profileTo: string
  /** Ouvre le menu de navigation (visible seulement en dessous de `lg`). */
  onOpenMenu: () => void
  /** Actions propres à un acteur (ex : raccourci Copilot de l'entrepreneur). */
  actions?: ReactNode
}

/** Barre du haut du dashboard, commune aux 3 acteurs : bouton menu (mobile),
 * titre de la page, actions de l'acteur et menu utilisateur. */
export default function Topbar({ title, roleLabel, profileTo, onOpenMenu, actions }: TopbarProps) {
  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center gap-3 border-b border-mist-100 bg-white px-4 lg:px-10">
      <button
        type="button"
        onClick={onOpenMenu}
        aria-label="Ouvrir le menu"
        className="-ml-2 flex h-11 w-11 items-center justify-center rounded-lg text-navy-900 hover:bg-mist-50 lg:hidden"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} className="h-5 w-5" aria-hidden="true">
          <path strokeLinecap="round" d="M3.75 6.75h16.5M3.75 12h16.5m-16.5 5.25h16.5" />
        </svg>
      </button>

      <p className="min-w-0 flex-1 truncate text-base font-semibold text-navy-900">{title}</p>

      {actions}
      {actions && <div className="hidden h-6 w-px bg-mist-100 sm:block" />}
      <UserMenu roleLabel={roleLabel} profileTo={profileTo} />
    </header>
  )
}
