import { useEffect, useState, type ReactNode } from "react"
import { Outlet, useLocation } from "react-router-dom"
import type { Role } from "../api/authApi"
import { CopilotProvider } from "../../entrepreneur/context/CopilotContext"
import Floating_copilot from "../../entrepreneur/components/copilot/Floating_copilot"
import { useSidebarCollapsed } from "../hooks/useSidebarCollapsed"
import { resolvePageTitle } from "./dashboardPageTitle"
import Sidebar, { type SidebarNavItem } from "./Sidebar"
import Topbar from "./Topbar"

interface DashboardLayoutProps {
  /** Rôle de l'acteur — pilote la couleur d'accent (voir index.css, `data-role`). */
  role: Role
  roleLabel: string
  navItems: SidebarNavItem[]
  profileTo: string
  // Copilot conformite (voir CopilotPage.tsx) -- entrepreneur
  // uniquement pour l'instant (Wink_context_project.md section 4 :
  // aucun copilot prevu pour chercheur/investisseur a ce stade). Ce
  // composant partage (DashboardLayout) reste utilise par les 3 acteurs,
  // donc ce prop est optionnel et false par defaut plutot que d'ajouter
  // une variante de layout juste pour ca.
  showCopilot?: boolean
  /** Actions propres à l'acteur dans la top bar (ex : raccourci Copilot). */
  topbarActions?: ReactNode
}

// Routes qui doivent utiliser toute la largeur disponible plutôt que la
// colonne centrée par défaut (pensée pour des formulaires d'onboarding en une
// colonne) — voir le commentaire sur FULL_WIDTH_ROUTES ci-dessous pour la
// dette technique assumée ici.
const FULL_WIDTH_ROUTES = [
  "/entrepreneur/plan-action",
  // Service 1.1.13 — deux volets synchronisés (copilot + document), a besoin
  // de toute la largeur pour la même raison que le graphe de plan-action.
  "/entrepreneur/mon-projet/pacte-fondateurs",
  "/entrepreneur/mon-projet/pacte-fondateurs-v2",
  // Service 1.1.4 — même mise en page 2 volets que le pacte ci-dessus
  // (StatutsSasPage.tsx), même besoin de largeur.
  "/entrepreneur/mon-projet/statuts",
  // Service 6.6.2 — le Copilot doit aussi utiliser toute la largeur.
  "/entrepreneur/copilot",
]

/**
 * Template de base du dashboard, commun aux 3 acteurs — élément de route
 * parent (voir App.tsx : EntrepreneurDashboardRoute/ChercheurDashboardRoute/
 * InvestisseurDashboardRoute) avec un <Outlet/> pour le contenu propre à
 * chaque page enfant (ex: MyProjectPage pour l'entrepreneur).
 *
 * navItems vide = dashboard minimal (chercheur/investisseur tant que leurs
 * incréments ne construisent pas encore de section métier) : la Sidebar reste
 * identique dans les deux cas, "Mon profil" et la déconnexion restent
 * disponibles — voir Sidebar.tsx.
 *
 * Largeur du contenu : `max-w-3xl` par défaut (colonne centrée, adaptée aux
 * formulaires d'onboarding), sauf pour les routes listées dans
 * `FULL_WIDTH_ROUTES` (ex: Plan d'action, dont le graphe de dépendances a
 * besoin de toute la largeur). Dette technique assumée : ce test sur
 * `pathname` est le moyen le plus simple d'exempter UNE route sans toucher à
 * chacune des ~15 pages existantes ; s'il faut un jour plus d'une exception,
 * remplacer par une métadonnée de route (`handle` + `useMatches()`) plutôt
 * que d'allonger cette liste au cas par cas.
 */
export default function DashboardLayout({
  role,
  roleLabel,
  navItems,
  profileTo,
  showCopilot = false,
  topbarActions,
}: DashboardLayoutProps) {
  const { pathname } = useLocation()
  const isFullWidth = FULL_WIDTH_ROUTES.includes(pathname)
  const [isMenuOpen, setIsMenuOpen] = useState(false)
  const { collapsed, toggle: toggleCollapsed } = useSidebarCollapsed()

  // Tiroir mobile : fermé à chaque changement de page, et par Échap.
  useEffect(() => {
    setIsMenuOpen(false)
  }, [pathname])
  useEffect(() => {
    if (!isMenuOpen) return
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setIsMenuOpen(false)
    }
    document.addEventListener("keydown", handleKeyDown)
    return () => document.removeEventListener("keydown", handleKeyDown)
  }, [isMenuOpen])

  const content = (
    <div data-role={role} className="flex min-h-screen bg-mist-50">
      {/* Desktop : sidebar fixe pleine hauteur. */}
      <div className="sticky top-0 z-30 hidden h-screen shrink-0 lg:block">
        <Sidebar roleLabel={roleLabel} navItems={navItems} collapsed={collapsed} onToggleCollapsed={toggleCollapsed} />
      </div>

      {/* Mobile : même sidebar dans un tiroir. */}
      {isMenuOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-navy-950/50" onClick={() => setIsMenuOpen(false)} aria-hidden="true" />
          <div className="absolute inset-y-0 left-0 shadow-[8px_0_32px_rgba(11,26,77,0.2)]">
            <Sidebar roleLabel={roleLabel} navItems={navItems} onNavigate={() => setIsMenuOpen(false)} />
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          title={resolvePageTitle(pathname, navItems, profileTo, roleLabel)}
          roleLabel={roleLabel}
          profileTo={profileTo}
          onOpenMenu={() => setIsMenuOpen(true)}
          actions={topbarActions}
        />
        <main className="flex-1 overflow-y-auto px-4 py-6 lg:px-10 lg:py-8">
          <div className={isFullWidth ? "" : "mx-auto max-w-3xl"}>
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )

  // CopilotProvider doit englober <Outlet/> : CopilotPage.tsx (l'entrée
  // "Copilot" de la sidebar, voir App.tsx) ET les pages de diagnostic
  // (bouton "Terminer") partagent le meme historique de conversation via
  // useCopilot() -- voir CopilotContext.tsx. N'enveloppe rien pour
  // chercheur/investisseur (showCopilot=false), pas de contexte inutile.
  return showCopilot ? (
    <CopilotProvider>
      {content}
      <Floating_copilot />
    </CopilotProvider>
  ) : content
}
