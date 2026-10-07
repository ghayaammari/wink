import { GoogleLogin } from "@react-oauth/google"
import { useLayoutEffect, useRef, useState } from "react"

const GOOGLE_MAX_WIDTH = 400 // limite imposée par Google Identity Services

interface GoogleAuthButtonProps {
  text: "signin_with" | "signup_with"
  onCredential: (credential: string) => void
  onError: () => void
}

/** Bouton Google blanc, de la largeur de son conteneur. Google n'accepte qu'une
 * largeur en pixels (200 à 400) : on mesure donc le conteneur et on la lui passe. */
export default function GoogleAuthButton({ text, onCredential, onError }: GoogleAuthButtonProps) {
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(GOOGLE_MAX_WIDTH)

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const update = () => setWidth(Math.min(GOOGLE_MAX_WIDTH, Math.max(200, Math.floor(el.clientWidth))))
    update()
    const observer = new ResizeObserver(update)
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  return (
    <div ref={ref} className="flex w-full justify-center">
      <GoogleLogin
        key={width} // le SDK ne redessine pas le bouton si la largeur change
        onSuccess={(res) => res.credential && onCredential(res.credential)}
        onError={onError}
        text={text}
        theme="outline"
        shape="pill"
        width={width}
      />
    </div>
  )
}
