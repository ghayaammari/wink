/**
 * Déclenche le téléchargement d'un Blob dans le navigateur. Factorisé ici car
 * utilisé à la fois par DocumentVaultPage.tsx (bouton télécharger d'une ligne)
 * et DocumentPreviewModal.tsx (bouton "Télécharger" du repli quand l'aperçu
 * n'est pas disponible) — même logique, pas de raison de la dupliquer.
 *
 * Cloudinary n'est plus référencé directement côté frontend (voir
 * documentVaultApi.ts), donc pas de simple `<a href="...">` possible : on
 * crée une URL d'objet temporaire, on simule le clic sur un lien `download`,
 * puis on la révoque immédiatement pour ne pas garder le Blob en mémoire.
 */
export function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

/**
 * Ouvre un fichier dans un NOUVEL ONGLET (visualiseur PDF natif du navigateur)
 * au lieu de le télécharger — pour le bouton « Ouvrir <fichier>.pdf » affiché
 * après la génération d'un pacte ou de statuts.
 *
 * `fetchFile` est une fonction (et non un Blob) pour une raison précise : le
 * nouvel onglet doit être réservé AVANT le `await`. Un `window.open` appelé
 * après une promesse asynchrone est jeté par le bloqueur de pop-ups de
 * tous les navigateurs, et l'utilisateur ne verrait rien se passer.
 *
 * Deux replis quand le navigateur refuse l'onglet (blocage, extensions) :
 * le téléchargement est déclenché à la place, et si même ça échoue l'erreur
 * est propagée à l'appelant pour être affichée.
 */
export async function openBlobInNewTab(
  fetchFile: () => Promise<{ blob: Blob; filename: string }>,
  filename: string,
): Promise<void> {
  const onglet = window.open("", "_blank")
  try {
    const { blob } = await fetchFile()
    if (onglet) {
      const url = URL.createObjectURL(blob)
      onglet.location.href = url
      // L'onglet a besoin de l'URL d'objet vivante pour afficher le PDF ;
      // on ne peut pas la révoquer à la fermeture de l'onglet, donc on lui
      // laisse une minute avant de libérer le Blob. La page qui a fait
      // l'appel reste en vie au moins aussi longtemps.
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
    } else {
      triggerBlobDownload(blob, filename)
    }
  } catch (err) {
    onglet?.close()
    throw err
  }
}
