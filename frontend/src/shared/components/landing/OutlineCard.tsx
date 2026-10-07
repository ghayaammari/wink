import type { ReactNode } from "react"

interface OutlineCardProps {
  /** Numéro affiché en haut à gauche (01, 02…). */
  index: number
  title: string
  /** Élément en haut à droite : flèche cliquable ou icône. */
  corner?: ReactNode
  children?: ReactNode
  className?: string
}

/** Carte à contour fin et numérotée, brique commune aux profils et aux fonctionnalités. */
export default function OutlineCard({ index, title, corner, children, className = "" }: OutlineCardProps) {
  return (
    <article
      className={`flex min-h-64 flex-col border border-navy-900/15 bg-white p-5 transition hover:border-navy-900/40 ${className}`}
    >
      <div className="flex items-start justify-between">
        <span className="text-xs text-navy-900/50">{String(index).padStart(2, "0")}</span>
        {corner}
      </div>
      <div className="mt-auto pt-10">
        <h3 className="text-xl font-light text-navy-900">{title}</h3>
        {children && <div className="mt-3 text-sm text-navy-900/70">{children}</div>}
      </div>
    </article>
  )
}
