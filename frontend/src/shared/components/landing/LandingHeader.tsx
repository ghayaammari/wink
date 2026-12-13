import { useState } from "react"
import { Link } from "react-router-dom"
import logo from "../../assets/wink-w-light.svg"
import LandingMenuOverlay, { MENU_ID } from "./LandingMenuOverlay"

/** En-tête fixe de la landing : logo, accès rapide, pastille « Menu » qui ouvre
 * le menu plein écran (voir LandingMenuOverlay). Reste au-dessus du menu pour
 * que le bouton « Fermer » soit toujours accessible. */
export default function LandingHeader() {
  const [menuOpen, setMenuOpen] = useState(false)

  return (
    <>
      <header className="fixed inset-x-0 top-0 z-40 bg-navy-900/90 backdrop-blur">
        <div className="flex items-center justify-between px-4 py-4 md:px-6">
          <Link to="/" className="flex items-center gap-2.5">
            <img src={logo} alt="" className="h-8 w-auto" />
            <span className="text-xl font-semibold tracking-tight text-white">
              Wink
            </span>
          </Link>

          <div className="flex items-center gap-2 sm:gap-3">
            <Link
              to="/login"
              className="hidden px-3 py-2 text-sm font-medium text-white/90 transition hover:text-white sm:block"
            >
              Se connecter
            </Link>
            <Link
              to="/signup"
              className="rounded-full bg-coral-500 px-4 py-2 text-sm font-medium text-navy-900 transition hover:bg-white"
            >
              Créer un compte
            </Link>
            <button
              type="button"
              aria-expanded={menuOpen}
              aria-controls={MENU_ID}
              onClick={() => setMenuOpen((open) => !open)}
              className="rounded-full border border-white/30 px-4 py-2 text-sm font-medium text-white transition hover:border-white"
            >
              {menuOpen ? "Fermer" : "Menu"}
            </button>
          </div>
        </div>
      </header>

      <LandingMenuOverlay open={menuOpen} onClose={() => setMenuOpen(false)} />
    </>
  )
}
