import type { SidebarNavItem } from "./Sidebar"

/** Titre affiché dans la top bar : le libellé de la nav qui correspond à
 * l'URL (sous-section d'abord, puis entrée de premier niveau, puis profil).
 * Aucune page n'a à déclarer son titre — la nav reste la source unique.
 * Repli sur `fallback` pour une route absente de la nav. */
export function resolvePageTitle(
  pathname: string,
  navItems: SidebarNavItem[],
  profileTo: string,
  fallback: string,
): string {
  const matches = (to: string) => pathname === to || pathname.startsWith(`${to}/`)

  for (const item of navItems) {
    const child = item.children?.find((c) => matches(c.to))
    if (child) return child.label
  }
  if (matches(profileTo)) return "Mon profil"
  // Le plus spécifique gagne : "Mon projet" (/mon-projet) est le préfixe de
  // pages qui ont leur propre entrée (ex: Documents → /mon-projet/coffre-fort).
  const item = navItems.filter((i) => matches(i.to)).sort((a, b) => b.to.length - a.to.length)[0]
  return item ? item.label : fallback
}
