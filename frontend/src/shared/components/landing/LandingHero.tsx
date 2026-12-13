import { motion, useReducedMotion } from "motion/react"
import { useEffect, useRef, useState } from "react"
import carte from "../../assets/wink-carte.png"

/** Accroche en quatre mots : 2 en haut, 2 en bas. Lus ensemble, ils forment la
 * phrase « Créez votre startup en toute conformité ». */
const TOP = ["Créez", "votre startup"]
const BOTTOM = ["en toute", "conformité"]

/** words : mots aux quatre coins · line : fine ligne au centre · composed : mots réunis, image ouverte. */
type Stage = "words" | "line" | "composed"

const EASE = [0.76, 0, 0.24, 1] as const
const RISE_EASE = [0.22, 1, 0.36, 1] as const
const LINE_AT_MS = 2800
const COMPOSED_AT_MS = 3700
const IMAGE_RATIO = 4 / 3

function Word({ children, delay, animated }: { children: string; delay: number; animated: boolean }) {
  return (
    // Le conteneur masque le mot ; le mot « remonte » depuis le bord du masque.
    <motion.span
      layout
      transition={{ layout: { duration: 1.8, ease: EASE } }}
      className="inline-block overflow-hidden pb-[0.12em]"
    >
      <motion.span
        className="inline-block"
        initial={animated ? { y: "110%" } : false}
        animate={{ y: 0 }}
        transition={{ duration: 1.2, ease: RISE_EASE, delay }}
      >
        {children}
      </motion.span>
    </motion.span>
  )
}

/** Accroche plein écran. Les mots arrivent aux quatre bords, une ligne apparaît
 * au centre et s'élargit en image pendant que les mots se rejoignent
 * horizontalement : ils restent en haut et en bas, l'image occupe toute la
 * hauteur libre entre eux. Les trajets des mots sont gérés par `layout` : on
 * change seulement la disposition (justify-between → centré), motion anime. */
export default function LandingHero() {
  const reducedMotion = useReducedMotion() ?? false
  const [stage, setStage] = useState<Stage>(reducedMotion ? "composed" : "words")
  const slotRef = useRef<HTMLDivElement>(null)
  const [slot, setSlot] = useState({ width: 0, height: 0 })

  useEffect(() => {
    if (reducedMotion) return
    const toLine = setTimeout(() => setStage("line"), LINE_AT_MS)
    const toComposed = setTimeout(() => setStage("composed"), COMPOSED_AT_MS)
    return () => {
      clearTimeout(toLine)
      clearTimeout(toComposed)
    }
  }, [reducedMotion])

  // Espace libre entre les deux lignes de mots : l'image s'y adapte, y compris au redimensionnement.
  useEffect(() => {
    const el = slotRef.current
    if (!el) return
    const observer = new ResizeObserver(([entry]) =>
      setSlot({ width: entry.contentRect.width, height: entry.contentRect.height }),
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  const composed = stage === "composed"
  const animated = !reducedMotion
  // Largeur finale : format 4/3 de la hauteur libre, sans dépasser l'écran.
  const imageWidth = Math.min(slot.height * IMAGE_RATIO, slot.width)
  const rowClass = `flex w-full text-3xl font-bold tracking-tight text-white sm:text-4xl md:text-5xl lg:text-6xl ${
    composed ? "justify-center gap-x-[0.3em]" : "justify-between"
  }`

  return (
    <section className="relative flex h-svh min-h-[560px] flex-col bg-[radial-gradient(60%_50%_at_75%_30%,rgba(99,102,241,0.28),transparent)] px-4 pt-20 pb-2 md:px-6">
      <h1 className={rowClass}>
        {TOP.map((word, index) => (
          <Word key={word} delay={index * 0.25} animated={animated}>
            {word}
          </Word>
        ))}
      </h1>

      {/* Espace libre : ligne (2 px) puis image, ouverte depuis le centre. */}
      <div ref={slotRef} className="flex min-h-0 flex-1 items-center justify-center py-1">
        <motion.div
          aria-hidden={stage === "words"}
          className="flex h-full shrink-0 items-center justify-center overflow-hidden bg-white/90"
          initial={animated ? { width: 0, opacity: 0 } : false}
          animate={{
            width: stage === "words" ? 0 : stage === "line" ? 2 : imageWidth,
            opacity: stage === "words" ? 0 : 1,
          }}
          transition={{ duration: composed ? 1.8 : 0.8, ease: EASE }}
        >
          <img
            src={carte}
            alt="Carte de visite Wink"
            className="h-full max-w-none shrink-0 object-cover"
            style={{ width: imageWidth }}
          />
        </motion.div>
      </div>

      <p className={rowClass}>
        {BOTTOM.map((word, index) => (
          <Word key={word} delay={0.7 + index * 0.25} animated={animated}>
            {word}
          </Word>
        ))}
      </p>
    </section>
  )
}
