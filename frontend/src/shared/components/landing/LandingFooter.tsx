import { Link } from "react-router-dom"

export default function LandingFooter() {
  return (
    <footer className="border-t border-white/10 bg-navy-900">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 px-4 py-6 text-sm text-white/60 sm:flex-row">
        <span>© {new Date().getFullYear()} Wink · La plateforme qui guide les startups françaises</span>
        <div className="flex gap-4">
          <Link to="/login" className="transition hover:text-white">
            Se connecter
          </Link>
          <Link to="/signup" className="transition hover:text-white">
            Créer un compte
          </Link>
        </div>
      </div>
    </footer>
  )
}
