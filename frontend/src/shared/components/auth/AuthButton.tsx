import type { ButtonHTMLAttributes } from "react"

interface AuthButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "outline"
  loading?: boolean
}

const VARIANTS = {
  primary: "rounded-lg bg-coral-500 text-navy-900 hover:bg-coral-600 hover:text-white",
  outline: "rounded-full border border-gray-300 text-gray-700 hover:border-gray-400",
}

/** Bouton des pages d'authentification — `loading` le désactive (évite le double envoi). */
export default function AuthButton({
  variant = "primary",
  loading = false,
  disabled,
  className = "",
  type = "button",
  ...props
}: AuthButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`w-full px-3 py-2 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant]} ${className}`}
      {...props}
    />
  )
}
