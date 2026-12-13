import type { ReactNode } from "react"
import { AnimatePresence, MotionConfig, motion } from "motion/react"
import logoColor from "../../assets/wink-w-color.svg"
import StepList, { type StepItem } from "./StepList"

interface OnboardingShellProps {
  steps: StepItem[]
  currentIndex: number
  onStepSelect: (index: number) => void
  /** Pourcentage affiché dans la jauge (0-100). Entrepreneur : complétion du
   * profil calculée côté backend. Chercheur/investisseur : progression par étapes. */
  completion: number
  /** Libellé au-dessus de la jauge — "Profil complété" n'a de sens que quand
   * le % vient réellement du profil, pas d'une simple progression d'étapes. */
  progressLabel?: string
  children: ReactNode
}

/** Gabarit commun des onboardings : panneau de progression à gauche (clair,
 * dégradé), écran de saisie à droite. Titre et sous-titre de la page sont lus
 * dans l'étape courante pour rester synchronisés avec le panneau. */
export default function OnboardingShell({ steps, currentIndex, onStepSelect, completion, progressLabel = "Profil complété", children }: OnboardingShellProps) {
  const current = steps[currentIndex]
  const percentage = Math.max(0, Math.min(100, completion))

  const progress = (
    <div className="flex flex-col gap-2">
      <div className="flex justify-between text-xs font-medium text-navy-900/70">
        <span>{progressLabel}</span>
        <span>{Math.round(percentage)} %</span>
      </div>
      <div
        className="h-1 rounded-full bg-navy-900/15"
        role="progressbar"
        aria-valuenow={Math.round(percentage)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={progressLabel}
      >
        <div className="h-1 rounded-full bg-coral-600 transition-[width]" style={{ width: `${percentage}%` }} />
      </div>
    </div>
  )

  return (
    <MotionConfig reducedMotion="user">
      <div className="min-h-screen bg-white text-navy-900 lg:flex">
        {/* Panneau fixe : logo et jauge restent épinglés, seule la liste d'étapes
            peut défiler (scrollbar masquée) si l'écran est trop bas. */}
        <aside className="hidden shrink-0 flex-col overflow-hidden rounded-r-[20px] border-r border-mist-100 bg-[linear-gradient(165deg,#E3E8F8_0%,#F1F3FC_52%,#FFE7E2_100%)] lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-[420px]">
          <div className="shrink-0 px-9 pt-8">
            <div className="flex items-center gap-2.5">
              <img src={logoColor} alt="" className="h-8 w-auto" />
              <span className="text-xl font-semibold tracking-tight">Wink</span>
            </div>
            <div className="mt-7">{progress}</div>
          </div>
          <nav
            className="mt-7 min-h-0 flex-1 overflow-y-auto px-9 pb-6 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
            aria-label="Étapes du profil"
          >
            <StepList steps={steps} currentIndex={currentIndex} onSelect={onStepSelect} />
          </nav>
        </aside>

        <div className="sticky top-0 z-10 border-b border-mist-100 bg-mist-50 px-4 py-4 lg:hidden">
          <div className="mb-3 flex items-center justify-between">
            <img src={logoColor} alt="Wink" className="h-7 w-auto" />
            <span className="text-xs font-semibold tracking-widest text-coral-600 uppercase">
              Étape {currentIndex + 1} sur {steps.length}
            </span>
          </div>
          {progress}
        </div>

        <main className="min-w-0 flex-1 px-4 py-8 lg:px-24 lg:py-16">
          <div className="max-w-[560px]">
            <p className="hidden text-xs font-semibold tracking-widest text-coral-600 uppercase lg:block">
              Étape {currentIndex + 1} sur {steps.length}
            </p>
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={current.id}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.18 }}
              >
                <h1 className="mt-2.5 text-3xl font-bold tracking-tight lg:text-4xl">{current.label}</h1>
                <p className="mt-3 text-base text-navy-900/70">{current.description}</p>
              </motion.div>
            </AnimatePresence>
            <div className="mt-9">{children}</div>
          </div>
        </main>
      </div>
    </MotionConfig>
  )
}
