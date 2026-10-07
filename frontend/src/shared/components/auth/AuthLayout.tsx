import { MotionConfig, motion } from "motion/react"
import type { ReactNode } from "react"
import { Link } from "react-router-dom"
import logoLight from "../../assets/wink-w-light.svg"
import logoColor from "../../assets/wink-w-color.svg"

const DEFAULT_BRAND_TITLE = "L'écosystème startup français, au même endroit."

interface AuthLayoutProps {
  /** Phrase du panneau de marque (masqué sous lg). Neutre par défaut. */
  brandTitle?: string
  title: string
  subtitle?: string
  children: ReactNode
  /** Ligne sous le formulaire (ex. « Pas encore de compte ? »). */
  footer?: ReactNode
}

/** Cadre commun des pages d'authentification : panneau de marque à gauche
 * (masqué sous lg), formulaire à droite. Ne contient aucune logique métier. */
export default function AuthLayout({ title, subtitle, children, footer, brandTitle = DEFAULT_BRAND_TITLE }: AuthLayoutProps) {
  return (
    <MotionConfig reducedMotion="user">
      <div className="grid min-h-screen bg-white text-gray-900 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <aside className="relative hidden flex-col overflow-hidden bg-navy-900 p-10 lg:flex">
          <Link to="/" className="flex items-center gap-2 self-start">
            <img src={logoLight} alt="" className="h-8" />
            <span className="text-lg font-semibold text-white">Wink</span>
          </Link>

          <div className="my-auto">
            <motion.h2
              key={brandTitle}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
              className="text-4xl font-semibold leading-tight text-white xl:text-5xl"
            >
              {brandTitle}
            </motion.h2>
          </div>
        </aside>

        <main className="flex flex-col px-4 py-6 md:px-10">
          <Link to="/" className="flex items-center gap-2 self-start lg:hidden">
            <img src={logoColor} alt="" className="h-7" />
            <span className="font-semibold text-navy-900">Wink</span>
          </Link>

          <div className="mx-auto flex w-full max-w-[400px] flex-1 flex-col justify-center gap-8 py-10">
            <header className="space-y-2">
              <h1 className="text-3xl font-semibold text-gray-900">{title}</h1>
              {subtitle && <p className="text-sm text-gray-500">{subtitle}</p>}
            </header>
            {children}
            {footer && <p className="text-center text-sm text-gray-500">{footer}</p>}
          </div>
        </main>
      </div>
    </MotionConfig>
  )
}
