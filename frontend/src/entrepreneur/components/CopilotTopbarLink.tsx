import { Link } from "react-router-dom"

/** Raccourci vers la page Copilot, affiché dans la top bar de l'entrepreneur. */
export default function CopilotTopbarLink() {
  return (
    <Link
      to="/entrepreneur/copilot"
      className="hidden h-10 items-center gap-2 rounded-full border border-gray-300 px-4 text-[13px] font-semibold text-navy-900 transition hover:border-navy-900/40 sm:flex"
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} className="h-4 w-4 text-(--accent)" aria-hidden="true">
        <path
          strokeLinecap="round"
          strokeLinejoin="round"
          d="M21 12c0 4.556-4.03 8.25-9 8.25a9.764 9.764 0 0 1-2.555-.337A5.972 5.972 0 0 1 5.41 20.97a5.969 5.969 0 0 1-.474-.065 4.48 4.48 0 0 0 .978-2.025c.09-.457-.133-.901-.5-1.185A8.959 8.959 0 0 1 3 12c0-4.556 4.03-8.25 9-8.25s9 3.694 9 8.25Z"
        />
      </svg>
      Demander au Copilot
    </Link>
  )
}
