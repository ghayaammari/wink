import { motion } from "motion/react"
import type { ReactNode } from "react"

/** Apparition douce d'une étape. À utiliser avec une `key` qui change à chaque
 * étape pour rejouer l'animation. Respecte prefers-reduced-motion via le
 * MotionConfig d'AuthLayout. */
export default function AuthStep({ children }: { children: ReactNode }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
      className="flex flex-col gap-4"
    >
      {children}
    </motion.div>
  )
}
