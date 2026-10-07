import type { CSSProperties } from "react"
import { Link } from "react-router-dom"

interface ActorCardProps {
  index: number
  role: string
  problem: string
  features: string[]
}

/** Couleur propre à chaque profil : fond de remplissage (--accent) et couleur du
 * texte posée dessus (--on). Fonds assez profonds pour que le blanc reste lisible (contraste ≥ 4,5). */
const ACCENTS = [
  { accent: "var(--color-coral-600)", on: "#ffffff" }, // entrepreneur
  { accent: "var(--color-sky-600)", on: "#ffffff" }, // chercheur
  { accent: "var(--color-navy-900)", on: "#ffffff" }, // investisseur
]

const IN_BASE_MS = 350 // les lignes apparaissent quand le remplissage est bien engagé
const IN_STEP_MS = 70
const OUT_STEP_MS = 50

/** Carte d'un profil. Écran large (lg) : au repos, numéro + flèche + titre ; au
 * survol (ou focus clavier), un fond se déploie depuis le carré de la flèche vers
 * le coin opposé, la flèche fait un demi-tour et le texte apparaît ligne par
 * ligne (il s'efface de bas en haut à la sortie). En dessous de lg (tablette,
 * mobile), pas de survol fiable : le texte reste affiché sous le titre. Toute la
 * carte est cliquable via le lien de la flèche (lien étiré). */
export default function ActorCard({ index, role, problem, features }: ActorCardProps) {
  const lines = [problem, ...features]
  const lastIndex = lines.length - 1
  const { accent, on } = ACCENTS[(index - 1) % ACCENTS.length]

  return (
    <article
      style={{ "--accent": accent, "--on": on } as CSSProperties}
      className="group relative flex h-full min-h-64 flex-col border border-navy-900/15 bg-white p-5 lg:aspect-square lg:min-h-[22rem]">
      {/* Fond : un carré posé sous la flèche au repos, qui s'étend à toute la carte au survol. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 hidden bg-(--accent) transition-[clip-path] delay-200 duration-700 ease-[cubic-bezier(0.76,0,0.24,1)] [clip-path:inset(20px_20px_calc(100%_-_52px)_calc(100%_-_52px))] group-focus-within:delay-0 group-focus-within:[clip-path:inset(0_0_0_0)] group-hover:delay-0 group-hover:[clip-path:inset(0_0_0_0)] motion-reduce:transition-none lg:block"
      />

      <div className="relative z-10 flex items-start justify-between">
        <span className="text-xs text-navy-900/50 transition-opacity duration-300 group-focus-within:opacity-0 group-hover:opacity-0 motion-reduce:transition-none">
          {String(index).padStart(2, "0")}
        </span>
        <Link
          to="/signup"
          aria-label={`Commencer en tant que ${role}`}
          className="flex h-8 w-8 items-center justify-center bg-(--accent) text-(--on) after:absolute after:inset-0 after:z-20"
        >
          <svg
            className="h-4 w-4 transition-transform duration-700 ease-[cubic-bezier(0.76,0,0.24,1)] group-focus-within:rotate-180 group-hover:rotate-180 motion-reduce:transition-none"
            fill="none"
            viewBox="0 0 24 24"
            strokeWidth={2}
            stroke="currentColor"
            aria-hidden="true"
          >
            <path strokeLinecap="round" strokeLinejoin="round" d="M7 17 17 7m0 0H8m9 0v9" />
          </svg>
        </Link>
      </div>

      <h3 className="relative z-10 mt-10 text-2xl font-semibold text-navy-900 transition-colors duration-500 group-focus-within:text-(--on) group-hover:text-(--on) motion-reduce:transition-none lg:mt-auto">
        {role}
      </h3>

      {/* Texte : toujours dans le DOM (lecteurs d'écran) ; masqué au repos sur écran large. */}
      <div className="relative z-10 mt-4 space-y-2 text-sm text-navy-900/80 lg:absolute lg:top-5 lg:right-16 lg:left-5 lg:mt-0 lg:text-(--on)">
        {lines.map((line, i) => (
          <p
            key={line}
            style={
              {
                "--in": `${IN_BASE_MS + i * IN_STEP_MS}ms`,
                "--out": `${(lastIndex - i) * OUT_STEP_MS}ms`,
              } as CSSProperties
            }
            className={`flex gap-2 transition-opacity duration-300 motion-reduce:transition-none lg:opacity-0 lg:[transition-delay:var(--out)] lg:group-focus-within:opacity-100 lg:group-focus-within:[transition-delay:var(--in)] lg:group-hover:opacity-100 lg:group-hover:[transition-delay:var(--in)] ${
              i === 0 ? "pb-1 text-base leading-snug font-semibold text-navy-900 lg:text-(--on)" : ""
            }`}
          >
            {i > 0 && (
              <span aria-hidden="true" className="text-coral-600 lg:text-(--on)">
                •
              </span>
            )}
            <span>{line}</span>
          </p>
        ))}
      </div>
    </article>
  )
}
