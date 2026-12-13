import { useEffect, useState } from "react"
import LandingActors from "../components/landing/LandingActors"
import LandingCta from "../components/landing/LandingCta"
import LandingFeatures from "../components/landing/LandingFeatures"
import LandingFooter from "../components/landing/LandingFooter"
import LandingHeader from "../components/landing/LandingHeader"
import LandingHero from "../components/landing/LandingHero"
import LandingHeroDetails from "../components/landing/LandingHeroDetails"
import LandingIntro from "../components/landing/LandingIntro"
import LandingSteps from "../components/landing/LandingSteps"
import { shouldPlayIntro } from "../components/landing/introState"

/** Page d'accueil publique (visiteur non connecté) — affichée sur "/" par
 * HomeRoute (App.tsx). Assemble les sections et orchestre l'intro de premier
 * lancement ; aucune logique métier. Contenu limité aux services réellement
 * implémentés (docs/Wink_context_implemente.md). */
export default function LandingPage() {
  const [introActive, setIntroActive] = useState(shouldPlayIntro)

  // Défilement doux vers les ancres, limité à cette page (rétabli en la quittant).
  useEffect(() => {
    const root = document.documentElement
    const previous = root.style.scrollBehavior
    root.style.scrollBehavior = "smooth"
    return () => {
      root.style.scrollBehavior = previous
    }
  }, [])

  return (
    <div className="min-h-screen bg-navy-900 text-white">
      {introActive && <LandingIntro onComplete={() => setIntroActive(false)} />}
      <LandingHeader />
      <main>
        {/* Le hero n'est monté qu'une fois l'intro finie, pour que ses animations d'entrée soient visibles. */}
        {introActive ? (
          <div className="min-h-screen" aria-hidden="true" />
        ) : (
          <>
            <LandingHero />
            <LandingHeroDetails />
          </>
        )}
        <LandingActors />
        <LandingSteps />
        <LandingFeatures />
        <LandingCta />
      </main>
      <LandingFooter />
    </div>
  )
}
