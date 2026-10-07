import { useAnimate } from "motion/react"
import { useEffect } from "react"
import logo from "../../assets/wink-w-light.svg"

const EASE_IN_OUT = [0.76, 0, 0.24, 1] as const
/** Courbe plus douce pour le rideau : départ et arrivée progressifs. */
const CURTAIN_EASE = [0.65, 0, 0.35, 1] as const

interface LandingIntroProps {
  /** Appelé quand le rideau est entièrement levé : la page est alors visible en entier. */
  onComplete: () => void
}

function wait(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

/** Intro : 4 repères groupés au centre s'écartent en cadre, le logo apparaît
 * par un balayage en diagonale, puis tout l'écran d'intro (fond, cadre, logo)
 * remonte comme un rideau et laisse voir la page (~3 s). */
export default function LandingIntro({ onComplete }: LandingIntroProps) {
  const [scope, animate] = useAnimate<HTMLDivElement>()

  useEffect(() => {
    // Chaque montage lance sa propre séquence, annulable. Sous React.StrictMode
    // (développement), le composant est monté, démonté puis remonté : la première
    // séquence est annulée, la seconde va jusqu'au bout.
    let cancelled = false
    let finished = false

    const root = document.documentElement
    const previousOverflow = root.style.overflow
    root.style.overflow = "hidden" // pas de défilement pendant l'intro

    function finish() {
      if (finished || cancelled) return
      finished = true
      root.style.overflow = previousOverflow
      onComplete()
    }

    async function run() {
      // 1. Les quatre repères, groupés en un petit bloc au centre, s'écartent en cadre.
      await wait(300)
      await animate(".intro-frame", { width: [8, 260], height: [8, 256] }, { duration: 1.0, ease: EASE_IN_OUT })
      // 2. Le logo apparaît par un balayage rapide, du coin haut-gauche vers le bas-droit.
      await animate(
        ".intro-logo",
        { clipPath: ["polygon(0% 0%, 0% 0%, 0% 0%)", "polygon(0% 0%, 300% 0%, 0% 300%)"] },
        { duration: 0.6, ease: "easeOut" },
      )
      await wait(1000)
      if (cancelled) return
      // 3. Rideau : l'écran d'intro entier remonte et révèle la page.
      await animate(scope.current, { y: ["0%", "-100%"] }, { duration: 1.6, ease: CURTAIN_EASE })
    }

    run()
      .catch(() => {
        // Une animation qui échoue ne doit jamais bloquer l'accès à la page.
      })
      .finally(finish)

    // Garde-fou : quoi qu'il arrive, la page est rendue après 8 s.
    const failsafe = setTimeout(finish, 8000)

    return () => {
      cancelled = true
      clearTimeout(failsafe)
      root.style.overflow = previousOverflow
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- séquence jouée au montage
  }, [])

  return (
    <div ref={scope} aria-hidden="true" className="fixed inset-0 z-50" style={{ backgroundColor: "#0b1a4d" }}>
      <div className="absolute inset-0 flex items-center justify-center">
        <div className="intro-frame relative flex items-center justify-center" style={{ width: 8, height: 8 }}>
          <span className="absolute -top-1 -left-1 h-2 w-2 bg-coral-500" />
          <span className="absolute -top-1 -right-1 h-2 w-2 bg-coral-500" />
          <span className="absolute -bottom-1 -left-1 h-2 w-2 bg-coral-500" />
          <span className="absolute -right-1 -bottom-1 h-2 w-2 bg-coral-500" />
          <img
            src={logo}
            alt=""
            className="intro-logo w-[170px] max-w-none shrink-0"
            style={{ clipPath: "polygon(0% 0%, 0% 0%, 0% 0%)" }}
          />
        </div>
      </div>
    </div>
  )
}
