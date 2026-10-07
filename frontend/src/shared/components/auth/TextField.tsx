import type { InputHTMLAttributes } from "react"

interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  /** Sert de placeholder et de nom accessible (pas de label visible, comme l'ancienne version). */
  label: string
}

/** Champ de formulaire des pages d'authentification. (À ne pas confondre avec
 * shared/components/Field.tsx, qui affiche une valeur en lecture seule.) */
export default function TextField({ label, className = "", ...props }: TextFieldProps) {
  return (
    <input
      placeholder={label}
      aria-label={label}
      className={`rounded-lg border border-gray-300 px-3 py-2 text-sm ${className}`}
      {...props}
    />
  )
}
