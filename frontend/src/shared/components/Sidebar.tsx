import { useEffect, useState, type FocusEvent, type MouseEvent, type ReactNode } from "react"
import { ChevronLeft, ChevronRight, type LucideIcon } from "lucide-react"
import { NavLink, useLocation } from "react-router-dom"
import logoColor from "../assets/wink-w-color.svg"

export interface SidebarNavChild {
  to: string
  label: string
  /** Icône de la sous-page : affichée devant le libellé, et seule dans le rail
   * replié (où les sous-pages remplacent leur groupe). */
  icon: LucideIcon
}

export interface SidebarNavItem {
  to: string
  label: string
  icon: ReactNode
  /** Correspondance exacte de l'URL (comme `end` de NavLink) — pour une
   * entrée "vue d'ensemble" dont l'URL est le préfixe de celles d'autres entrées. */
  end?: boolean
  /** Sous-sections en liste déroulante (ex: "Mon projet" → Informations
   * générales/légales, Vitrine publique). Dépliée automatiquement dès que
   * l'URL courante est sous `to` — pas de bouton "replier/déplier" séparé
   * pour rester minimaliste : le groupe s'ouvre quand on y est, se referme
   * quand on le quitte. */
  children?: SidebarNavChild[]
  /** Alternative a `children` pour un contenu deroulant dynamique (pas une
   * liste fixe de routes) -- ex: l'historique des conversations du copilot
   * (voir CopilotSidebarConversations.tsx), qui depend de donnees chargees
   * a l'execution, pas de routes connues a l'avance. Mutuellement exclusif
   * avec `children` : si les deux sont fournis, `renderChildren` gagne.
   * Sidebar.tsx reste generique (partage par les 3 acteurs) : il ne connait
   * rien du copilot, juste un slot de rendu. */
  renderChildren?: () => ReactNode
}

interface SidebarProps {
  roleLabel: string
  navItems: SidebarNavItem[]
  /** Appelé après un clic sur un lien — sert à refermer le tiroir mobile. */
  onNavigate?: () => void
  /** Mode rail : icônes seules, libellé en infobulle au survol/focus. */
  collapsed?: boolean
  /** Si fourni, affiche le bouton replier/déplier (absent dans le tiroir mobile). */
  onToggleCollapsed?: () => void
}

interface TooltipState {
  label: string
  top: number
  left: number
}

const ICON_CHEVRON = <path strokeLinecap="round" strokeLinejoin="round" d="m8.25 4.5 7.5 7.5-7.5 7.5" />

const isPathActive = (pathname: string, to: string) => pathname === to || pathname.startsWith(`${to}/`)

/** Vrai si une autre sous-page est sous l'URL de `child` (ex: /recherche et
 * /recherche/interessantes) : `child` doit alors être actif en correspondance
 * exacte, sinon les deux s'allument ensemble. */
const hasNestedSibling = (siblings: SidebarNavChild[], child: SidebarNavChild) =>
  siblings.some((other) => other.to !== child.to && other.to.startsWith(`${child.to}/`))

function NavIcon({ children, className = "h-5 w-5" }: { children: ReactNode; className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      className={`shrink-0 ${className}`}
      aria-hidden="true"
    >
      {children}
    </svg>
  )
}

/**
 * Sidebar partagée par les 3 acteurs — navigation métier uniquement. "Mon
 * profil" et la déconnexion vivent dans le menu utilisateur de la top bar
 * (voir UserMenu.tsx). La couleur d'accent (item actif, badge de rôle) vient
 * de la variable CSS `--accent-tint`/`--accent` posée par DashboardLayout
 * selon le rôle : ce composant ne connaît aucune couleur d'acteur.
 *
 * Mode replié (`collapsed`) : rail d'icônes, libellé en infobulle. Dette
 * technique assumée : les sous-sections (ex: "Mon projet") ne sont pas
 * visibles dans le rail ; le clic ouvre la page du groupe. Si ça gêne, ajouter
 * un menu flottant au survol plutôt que de déplier le rail.
 */
export default function Sidebar({ roleLabel, navItems, onNavigate, collapsed = false, onToggleCollapsed }: SidebarProps) {
  const location = useLocation()
  const [tooltip, setTooltip] = useState<TooltipState | null>(null)
  // Choix manuels d'ouverture/fermeture des groupes (clé = `to` du groupe).
  // Sans choix, un groupe est ouvert si on est dans une de ses pages. Remis à
  // zéro à chaque navigation : un groupe fermé à la main se rouvre tout seul
  // quand on y arrive par un lien.
  const [manualOpen, setManualOpen] = useState<Record<string, boolean>>({})
  useEffect(() => {
    setManualOpen({})
  }, [location.pathname])

  // Infobulle en `position: fixed` : la zone de navigation défile
  // (overflow-y: auto), ce qui couperait une infobulle posée en absolu à
  // droite d'un item.
  function showTooltip(event: MouseEvent<HTMLElement> | FocusEvent<HTMLElement>, label: string) {
    if (!collapsed) return
    const rect = event.currentTarget.getBoundingClientRect()
    setTooltip({ label, top: rect.top + rect.height / 2, left: rect.right + 10 })
  }
  const hideTooltip = () => setTooltip(null)

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `flex h-10 items-center rounded-lg text-sm transition ${collapsed ? "justify-center" : "gap-3 px-3"} ${
      isActive
        ? "bg-(--accent-tint) font-semibold text-navy-900"
        : "font-medium text-navy-900/70 hover:bg-mist-50 hover:text-navy-900"
    }`

  const childLinkClass = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-[13px] transition ${
      isActive ? "bg-mist-50 font-semibold text-navy-900" : "text-navy-900/70 hover:bg-mist-50 hover:text-navy-900"
    }`

  return (
    <aside
      className={`relative flex h-full shrink-0 flex-col gap-5 border-r border-mist-100 bg-white py-5 transition-[width] duration-200 ${
        collapsed ? "w-[72px] px-3" : "w-64 px-4"
      }`}
    >
      {onToggleCollapsed && (
        <button
          type="button"
          onClick={() => {
            hideTooltip()
            onToggleCollapsed()
          }}
          aria-label={collapsed ? "Déplier le menu" : "Replier le menu"}
          aria-expanded={!collapsed}
          className="absolute top-[26px] -right-3 z-10 flex h-6 w-6 items-center justify-center rounded-full border border-mist-100 bg-white text-navy-900/60 shadow-sm transition hover:bg-mist-50 hover:text-navy-900"
        >
          {collapsed ? <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" /> : <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />}
        </button>
      )}

      <div className={`flex items-center gap-2.5 ${collapsed ? "justify-center" : "px-2"}`}>
        <img src={logoColor} alt={collapsed ? "Wink" : ""} className="h-7 w-auto" />
        {!collapsed && (
          <>
            <span className="text-[19px] font-semibold tracking-tight text-navy-900">Wink</span>
            <span className="ml-auto rounded-full bg-(--accent-tint) px-2.5 py-0.5 text-[11px] font-semibold text-navy-900">
              {roleLabel}
            </span>
          </>
        )}
      </div>

      {/* Zone défilante : une liste longue (ex: "Mon projet" déplié) ne pousse
          plus rien hors de l'écran. */}
      <nav
        aria-label="Navigation principale"
        onScroll={hideTooltip}
        className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      >
        {navItems.map((item, index) => {
          // Rail replié : les sous-pages d'un groupe prennent la place du groupe
          // (une icône chacune, libellé en infobulle), séparées du groupe
          // précédent par un trait. Un groupe à contenu dynamique
          // (`renderChildren`, ex: Copilot) garde sa propre icône.
          const railChildren = item.children
          if (collapsed && railChildren && !item.renderChildren) {
            return (
              <div
                key={item.to}
                className={`flex flex-col gap-0.5 ${index > 0 ? "mt-1.5 border-t border-mist-100 pt-1.5" : ""}`}
              >
                {/* Page d'accueil du groupe (ex: Identité du projet) : si son URL
                    n'est celle d'aucune sous-page, elle garde sa propre icône. */}
                {!railChildren.some((child) => child.to === item.to) && (
                  <NavLink
                    to={item.to}
                    end={item.end}
                    onClick={onNavigate}
                    className={linkClass}
                    aria-label={item.label}
                    onMouseEnter={(event) => showTooltip(event, item.label)}
                    onMouseLeave={hideTooltip}
                    onFocus={(event) => showTooltip(event, item.label)}
                    onBlur={hideTooltip}
                  >
                    {({ isActive }) => (
                      <NavIcon className={`h-5 w-5 ${isActive ? "text-(--accent)" : "text-navy-900/45"}`}>{item.icon}</NavIcon>
                    )}
                  </NavLink>
                )}
                {railChildren.map((child) => (
                  <NavLink
                    key={child.to}
                    to={child.to}
                    end={hasNestedSibling(railChildren, child)}
                    onClick={onNavigate}
                    className={linkClass}
                    aria-label={child.label}
                    onMouseEnter={(event) => showTooltip(event, child.label)}
                    onMouseLeave={hideTooltip}
                    onFocus={(event) => showTooltip(event, child.label)}
                    onBlur={hideTooltip}
                  >
                    {({ isActive }) => (
                      <child.icon
                        className={`h-5 w-5 shrink-0 ${isActive ? "text-(--accent)" : "text-navy-900/45"}`}
                        strokeWidth={1.6}
                        aria-hidden="true"
                      />
                    )}
                  </NavLink>
                ))}
              </div>
            )
          }

          const hasChildren = Boolean(item.children ?? item.renderChildren)
          // Rail replié : pas de sous-liste (voir note sur la dette technique
          // dans le commentaire du composant) — le clic mène à la page du groupe.
          // Un groupe est actif/ouvert dès qu'une de ses pages l'est : son `to`
          // (première page) ne suffit pas, les pages d'un groupe n'ont pas de
          // préfixe d'URL commun.
          const isGroupCurrent = Boolean(item.children?.some((child) => isPathActive(location.pathname, child.to)))
          const isInsideGroup =
            isGroupCurrent || (item.end ? location.pathname === item.to : isPathActive(location.pathname, item.to))
          const isGroupOpen = !collapsed && hasChildren && (manualOpen[item.to] ?? isInsideGroup)

          // Clic sur un groupe : ouvre/ferme la liste. On ne navigue que si on
          // l'ouvre depuis l'extérieur (le groupe mène alors à sa première
          // page) ; fermer ou rouvrir depuis l'intérieur ne change pas de page.
          // Groupe avec page d'accueil propre (ex: Identité du projet) : le clic
          // ouvre cette page tant qu'on n'y est pas ; ouvrir/fermer la liste
          // ne se fait que depuis la page elle-même.
          const hasLandingPage = !item.children?.some((child) => child.to === item.to)
          const handleGroupClick = (event: MouseEvent<HTMLAnchorElement>) => {
            if (collapsed) return
            if (hasLandingPage && location.pathname !== item.to) return
            if (isGroupOpen || isInsideGroup) {
              event.preventDefault()
              setManualOpen((previous) => ({ ...previous, [item.to]: !isGroupOpen }))
            }
          }
          return (
            <div key={item.to} className="flex flex-col gap-0.5">
              <NavLink
                to={item.to}
                onClick={hasChildren ? handleGroupClick : onNavigate}
                aria-expanded={hasChildren && !collapsed ? isGroupOpen : undefined}
                end={item.end}
                className={({ isActive }) => linkClass({ isActive: isActive || isGroupCurrent })}
                aria-label={collapsed ? item.label : undefined}
                onMouseEnter={(event) => showTooltip(event, item.label)}
                onMouseLeave={hideTooltip}
                onFocus={(event) => showTooltip(event, item.label)}
                onBlur={hideTooltip}
              >
                {({ isActive: isLinkActive }) => {
                  const isActive = isLinkActive || isGroupCurrent
                  return (
                  <>
                    <NavIcon className={`h-5 w-5 ${isActive ? "text-(--accent)" : "text-navy-900/45"}`}>{item.icon}</NavIcon>
                    {!collapsed && <span className="flex-1">{item.label}</span>}
                    {!collapsed && hasChildren && (
                      <NavIcon className={`h-3.5 w-3.5 text-navy-900/45 transition-transform ${isGroupOpen ? "rotate-90" : ""}`}>
                        {ICON_CHEVRON}
                      </NavIcon>
                    )}
                  </>
                  )
                }}
              </NavLink>

              {isGroupOpen && item.renderChildren && item.renderChildren()}

              {isGroupOpen && !item.renderChildren && item.children && (
                <div className="mt-0.5 mb-1.5 ml-[21px] flex flex-col gap-px border-l border-mist-100 pl-3.5">
                  {item.children.map((child) => (
                    <NavLink
                      key={child.to}
                      to={child.to}
                      end={hasNestedSibling(item.children!, child)}
                      onClick={onNavigate}
                      className={childLinkClass}
                    >
                      {({ isActive }) => (
                        <>
                          <child.icon
                            className={`h-4 w-4 shrink-0 ${isActive ? "text-(--accent)" : "text-navy-900/45"}`}
                            strokeWidth={1.6}
                            aria-hidden="true"
                          />
                          {child.label}
                        </>
                      )}
                    </NavLink>
                  ))}
                </div>
              )}
            </div>
          )
        })}
      </nav>

      {collapsed && tooltip && (
        <div
          role="tooltip"
          style={{ top: tooltip.top, left: tooltip.left }}
          className="pointer-events-none fixed z-50 -translate-y-1/2 rounded-md bg-navy-900 px-2.5 py-1.5 text-xs font-medium whitespace-nowrap text-white shadow-lg"
        >
          {tooltip.label}
        </div>
      )}
    </aside>
  )
}
