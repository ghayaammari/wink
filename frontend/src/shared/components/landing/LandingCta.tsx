import { Link } from "react-router-dom"
import Reveal from "./Reveal"

/** Appel à l'action final, avant le pied de page. */
export default function LandingCta() {
  return (
    <section className="bg-navy-900 text-white">
      <div className="mx-auto max-w-4xl px-4 py-24 text-center md:py-32">
      <Reveal>
        <h2 className="text-4xl font-light tracking-tight text-white md:text-6xl">Prêt à démarrer ?</h2>
        <p className="mx-auto mt-5 max-w-xl text-white/70">
          Créez votre compte et choisissez votre profil : entrepreneur, chercheur ou investisseur.
        </p>
        <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
          <Link
            to="/signup"
            className="rounded-full bg-coral-500 px-6 py-3 text-sm font-medium text-navy-900 transition hover:bg-white"
          >
            Créer mon compte
          </Link>
          <Link
            to="/login"
            className="rounded-full border border-white/30 px-6 py-3 text-sm font-medium text-white transition hover:border-white"
          >
            Se connecter
          </Link>
        </div>
      </Reveal>
      </div>
    </section>
  )
}
