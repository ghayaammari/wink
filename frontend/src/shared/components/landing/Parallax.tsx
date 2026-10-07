import { motion, useReducedMotion, useScroll, useTransform } from "motion/react"
import { type ReactNode, useRef } from "react"
import useIsDesktop from "./useIsDesktop"

interface ParallaxProps {
  children: ReactNode
  /** Amplitude du décalage vertical en pixels : des valeurs différentes d'un
   * bloc à l'autre donnent des vitesses de défilement différentes. */
  distance?: number
  className?: string
}

/** Décale verticalement son contenu au fil du défilement. Désactivé sur mobile
 * et si l'utilisateur a demandé de réduire les animations. */
export default function Parallax({ children, distance = 60, className }: ParallaxProps) {
  const ref = useRef<HTMLDivElement>(null)
  const reduceMotion = useReducedMotion()
  const isDesktop = useIsDesktop()
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start end", "end start"] })
  const y = useTransform(scrollYProgress, [0, 1], [distance, -distance])

  return (
    <motion.div ref={ref} style={isDesktop && !reduceMotion ? { y } : undefined} className={className}>
      {children}
    </motion.div>
  )
}
