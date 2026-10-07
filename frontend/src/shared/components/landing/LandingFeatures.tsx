import OutlineCard from "./OutlineCard"
import Parallax from "./Parallax"
import Reveal from "./Reveal"

// Icônes : mêmes tracés que la navigation de App.tsx (cohérence visuelle).
const ICON_CHECKLIST = "M9 12.75 11.25 15 15 9.75M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z"
const ICON_DOCUMENT =
  "M19.5 14.25v-2.625a3.375 3.375 0 0 0-3.375-3.375h-1.5A1.125 1.125 0 0 1 13.5 7.125v-1.5a3.375 3.375 0 0 0-3.375-3.375H8.25m3.75 9v6m3-3H9m1.5-12H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 0 0-9-9Z"
const ICON_SEARCH = "m21 21-5.197-5.197m0 0A7.5 7.5 0 1 0 5.196 5.196a7.5 7.5 0 0 0 10.607 10.607Z"
const ICON_SHIELD =
  "M9 12.75 11.25 15 15 9.75M12 3c-2.755 0-5.455.232-8.083.678-.795.134-1.417.79-1.417 1.615V9.75c0 5.19 3.045 9.673 7.5 11.75 4.455-2.077 7.5-6.56 7.5-11.75V5.293c0-.825-.622-1.48-1.417-1.615A48.09 48.09 0 0 0 12 3Z"
const ICON_PITCH =
  "M3.75 5.25h16.5M3.75 5.25v10.5a1.5 1.5 0 0 0 1.5 1.5h4.5m-6-12h16.5m0 0v10.5a1.5 1.5 0 0 1-1.5 1.5h-4.5m-6 0-1.5 3.75m7.5-3.75 1.5 3.75m-9 0h10.5M9 12.75l2.25-2.25 2.25 1.5 3-3"
const ICON_CHAT =
  "M20.25 8.511c.884.284 1.5 1.128 1.5 2.097v4.286c0 1.136-.847 2.1-1.98 2.193-.34.027-.68.052-1.02.072v3.091l-3-3c-1.354 0-2.694-.055-4.02-.163a2.115 2.115 0 0 1-.825-.242m9.345-8.334a2.126 2.126 0 0 0-.476-.095 48.64 48.64 0 0 0-8.048 0c-1.131.094-1.976 1.057-1.976 2.192v4.286c0 .837.46 1.58 1.155 1.951m9.345-8.334V6.637c0-1.621-1.152-3.026-2.76-3.235A48.455 48.455 0 0 0 11.25 3c-2.115 0-4.198.137-6.24.402-1.608.209-2.76 1.614-2.76 3.235v6.226c0 1.621 1.152 3.026 2.76 3.235.577.075 1.157.14 1.74.194V21l4.155-4.155"
const ICON_INVESTMENT =
  "M2.25 18 9 11.25l4.306 4.306a11.95 11.95 0 0 1 5.814-5.518l2.74-1.22m0 0-5.94-2.281m5.94 2.28-2.28 5.941"

interface Feature {
  title: string
  text: string
  iconPath: string
}

const FEATURES: Feature[] = [
  {
    title: "Plan d'action de création",
    text: "24 étapes adaptées à votre projet, avec suivi et preuves.",
    iconPath: ICON_CHECKLIST,
  },
  {
    title: "Documents juridiques guidés",
    text: "Pacte de fondateurs, statuts et annonce légale, avec l'impact des clauses expliqué.",
    iconPath: ICON_DOCUMENT,
  },
  {
    title: "Audit de vos documents",
    text: "Contrôle de cohérence et de complétude, avec rapport d'analyse.",
    iconPath: ICON_SEARCH,
  },
  {
    title: "Conformité réglementaire",
    text: "Diagnostics RGPD, AIPD, AI Act, HealthTech, FinTech et SecNumCloud, avec score et rapports PDF.",
    iconPath: ICON_SHIELD,
  },
  {
    title: "Pitch deck",
    text: "Un PowerPoint de 11 diapositives généré à partir de votre projet.",
    iconPath: ICON_PITCH,
  },
  {
    title: "Offres et chercheurs recommandés",
    text: "Financements et chercheurs adaptés à votre projet, avec l'explication de leur pertinence.",
    iconPath: ICON_INVESTMENT,
  },
  {
    title: "Assistant",
    text: "Posez vos questions sur la conformité, la réglementation ou vos documents juridiques.",
    iconPath: ICON_CHAT,
  },
]

// 3 colonnes (2, 3 puis 2 cartes), chacune avec sa propre amplitude de parallaxe.
const COLUMNS = [
  { indexes: [0, 3], distance: 20 },
  { indexes: [1, 4, 6], distance: 70 },
  { indexes: [2, 5], distance: 40 },
]

function FeatureIcon({ path }: { path: string }) {
  return (
    <svg className="h-6 w-6 text-coral-600" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor" aria-hidden="true">
      <path strokeLinecap="round" strokeLinejoin="round" d={path} />
    </svg>
  )
}

/** Fonctionnalités entrepreneur réellement livrées (voir docs/Wink_context_implemente.md). */
export default function LandingFeatures() {
  return (
    <section id="fonctionnalites" className="scroll-mt-20 bg-mist-50 text-navy-900">
      <div className="mx-auto max-w-6xl px-4 py-20 md:py-28">
      <Reveal>
        <h2 className="max-w-2xl text-4xl font-light tracking-tight text-navy-900 md:text-5xl">Nos services</h2>
        <p className="mt-4 max-w-xl text-navy-900/70">Des outils adaptés à votre stade, votre secteur et votre projet.</p>
      </Reveal>

      <div className="mt-14 grid gap-6 md:grid-cols-3 md:pb-24">
        {COLUMNS.map((column) => (
          <Parallax key={column.indexes.join("-")} distance={column.distance} className="flex flex-col gap-6">
            {column.indexes.map((featureIndex) => {
              const feature = FEATURES[featureIndex]
              return (
                <OutlineCard
                  key={feature.title}
                  index={featureIndex + 1}
                  title={feature.title}
                  corner={<FeatureIcon path={feature.iconPath} />}
                >
                  {feature.text}
                </OutlineCard>
              )
            })}
          </Parallax>
        ))}
      </div>
      </div>
    </section>
  )
}
