import { Link } from "react-router-dom"
import Parallax from "./Parallax"
import Reveal from "./Reveal"

const HIGHLIGHTS = ["Cadre légal français", "Textes officiels vérifiés par un humain", "Sources citées"]

const STATS = [
  { value: "24", label: "étapes de création suivies" },
  { value: "6", label: "diagnostics de conformité" },
  { value: "3", label: "profils : entrepreneur, chercheur, investisseur" },
]

/** Suite du hero, sous l'animation d'accroche : promesse, appel à l'action et
 * repères chiffrés (tous vérifiables dans le produit). */
export default function LandingHeroDetails() {
  return (
    <section className="relative overflow-hidden bg-mist-50 py-20 text-navy-900 md:py-28">
      <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 md:grid-cols-[1.4fr_1fr]">
        <div>
          <Reveal>
            <p className="mb-5 text-sm text-coral-600">La plateforme de l'écosystème startup français</p>
          </Reveal>
          <Reveal delay={0.1}>
            <h2 className="text-3xl font-light tracking-tight text-navy-900 md:text-4xl lg:text-5xl">
              Wink guide les entrepreneurs de l'idée à la création de leur startup en France, et les met en relation avec
              des chercheurs et des investisseurs.
            </h2>
          </Reveal>
          <Reveal delay={0.2}>
            <p className="mt-6 max-w-xl text-lg text-navy-900/70">
              Plan d'action, documents juridiques, diagnostics de conformité, pitch deck : tout ce qu'il faut pour créer
              votre startup en règle.
            </p>
          </Reveal>
          <Reveal delay={0.3}>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Link
                to="/signup"
                className="rounded-full bg-coral-500 px-6 py-3 text-center text-sm font-medium text-navy-900 transition hover:bg-white"
              >
                Créer mon compte
              </Link>
              <Link
                to="/login"
                className="rounded-full border border-navy-900/25 px-6 py-3 text-center text-sm font-medium text-navy-900 transition hover:border-navy-900"
              >
                Se connecter
              </Link>
            </div>
          </Reveal>
        </div>

        <Parallax distance={40}>
          <div className="relative border border-navy-900/15 bg-white p-6">
            {/* Repères d'angle du cadre */}
            <span aria-hidden="true" className="absolute -top-1 -left-1 h-2 w-2 bg-coral-500" />
            <span aria-hidden="true" className="absolute -top-1 -right-1 h-2 w-2 bg-coral-500" />
            <span aria-hidden="true" className="absolute -bottom-1 -left-1 h-2 w-2 bg-coral-500" />
            <span aria-hidden="true" className="absolute -right-1 -bottom-1 h-2 w-2 bg-coral-500" />
            <dl className="space-y-6">
              {STATS.map((stat) => (
                <div key={stat.label}>
                  <dt className="text-5xl font-light text-navy-900">{stat.value}</dt>
                  <dd className="mt-1 text-sm text-navy-900/70">{stat.label}</dd>
                </div>
              ))}
            </dl>
          </div>
        </Parallax>
      </div>

      <ul className="mx-auto mt-16 flex max-w-6xl flex-col gap-3 px-4 text-sm text-navy-900/70 sm:flex-row sm:gap-8">
        {HIGHLIGHTS.map((item) => (
          <li key={item} className="flex items-center gap-2">
            <svg className="h-4 w-4 text-coral-600" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor" aria-hidden="true">
              <path strokeLinecap="round" strokeLinejoin="round" d="m4.5 12.75 6 6 9-13.5" />
            </svg>
            {item}
          </li>
        ))}
      </ul>
    </section>
  )
}
