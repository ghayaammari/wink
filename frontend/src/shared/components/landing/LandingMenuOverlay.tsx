import { AnimatePresence, motion } from "motion/react"
import { useEffect } from "react"
import { Link } from "react-router-dom"

export const MENU_ID = "landing-menu"

const LINKS = [
  { href: "#acteurs", label: "Pour qui" },
  { href: "#parcours", label: "Le parcours" },
  { href: "#fonctionnalites", label: "Services" },
]

interface LandingMenuOverlayProps {
  open: boolean
  onClose: () => void
}

/** Menu plein écran ouvert depuis la pastille « Menu » de l'en-tête.
 * Se ferme avec Échap, ou au clic sur un lien. */
export default function LandingMenuOverlay({ open, onClose }: LandingMenuOverlayProps) {
  useEffect(() => {
    if (!open) return
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose()
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [open, onClose])

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          id={MENU_ID}
          role="dialog"
          aria-modal="true"
          aria-label="Menu"
          className="fixed inset-0 z-30 flex flex-col justify-center bg-navy-950 px-6"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.25 }}
        >
          <nav className="mx-auto w-full max-w-3xl">
            <ul className="space-y-2">
              {LINKS.map((link, index) => (
                <li key={link.href}>
                  <a
                    href={link.href}
                    onClick={onClose}
                    className="flex items-baseline gap-4 text-4xl font-light tracking-tight text-white transition hover:text-coral-500 md:text-6xl"
                  >
                    <span className="text-sm text-white/50">{String(index + 1).padStart(2, "0")}</span>
                    {link.label}
                  </a>
                </li>
              ))}
            </ul>
            <div className="mt-10 flex gap-3">
              <Link
                to="/signup"
                className="rounded-full bg-coral-500 px-6 py-3 text-sm font-medium text-navy-900 transition hover:bg-white"
              >
                Créer un compte
              </Link>
              <Link
                to="/login"
                className="rounded-full border border-white/30 px-6 py-3 text-sm font-medium text-white transition hover:border-white"
              >
                Se connecter
              </Link>
            </div>
          </nav>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
