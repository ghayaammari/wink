import { useState, type FormEvent } from "react"
import { useLocation } from "react-router-dom"
import type { CopilotMessageContext } from "../../api/copilotApi"
import { useCopilot, type CopilotDisplayMessage } from "../../context/CopilotContext"

/**
 * Pages ou le Floating Copilot ne doit pas apparaitre :
 * - la page Copilot complete, qui possede deja son propre affichage ;
 * - les pages de gestion du profil, ou un dialogue flottant gene la saisie.
 *
 * Le composant reste monte par DashboardLayout : la decision est prise ici
 * pour garder une seule source de verite sur les routes, sansucocher d'exceptions
 * dans chaque page.
 */
const HIDDEN_PATHS = new Set([
  "/entrepreneur/copilot",
  "/entrepreneur/profile",
  "/entrepreneur/mon-projet/informations-generales",
  "/entrepreneur/mon-projet/informations-legales",
  "/entrepreneur/mon-projet/equipe-capital",
  "/entrepreneur/mon-projet/dirigeants",
  "/entrepreneur/mon-projet/vitrine-publique",
])

function contextLabel(pageContext: CopilotMessageContext): string {
  if (pageContext.document_type === "pacte_fondateurs") return "Pacte de fondateurs"
  if (pageContext.document_type === "statuts") return "Statuts"
  if (typeof pageContext.topic === "string" && pageContext.topic && pageContext.topic !== "general") {
    return pageContext.topic
  }
  return "Question générale"
}

function sourceLabel(source: Record<string, unknown>): string {
  if (typeof source.citation === "string" && source.citation.trim()) return source.citation
  const type = typeof source.source_type === "string" ? source.source_type : null
  const id = typeof source.source_id === "string" ? source.source_id : null
  if (type && id) return `${type} (${id})`
  return type ?? id ?? "Source"
}

function MessageSources({ message }: { message: CopilotDisplayMessage }) {
  if (message.role === "user" || !message.sources || message.sources.length === 0) return null
  return (
    <ul className="mt-2 space-y-1 border-t border-slate-200 pt-2 text-xs text-slate-500">
      {message.sources.map((source, index) => (
        <li key={`${source.source_type ?? "source"}-${source.source_id ?? index}-${index}`}>
          {sourceLabel(source)}
        </li>
      ))}
    </ul>
  )
}

/**
 * Bulle de copilot globale de l'espace entrepreneur. Elle ne possède pas son
 * propre historique : elle lit et écrit dans CopilotContext, comme la page
 * Copilot et la sidebar. Le contexte de page est envoyé avec le message mais
 * ne decide jamais seul du routage (voir orchestrateur backend).
 */
export default function Floating_copilot() {
  const { pathname } = useLocation()
  const {
    projectId,
    messages,
    pageContext,
    isSending,
    sendError,
    clearSendError,
    sendMessage,
  } = useCopilot()
  const [isOpen, setIsOpen] = useState(false)
  const [draft, setDraft] = useState("")

  if (HIDDEN_PATHS.has(pathname)) return null

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const content = draft.trim()
    if (!content || isSending || !projectId) return
    clearSendError()
    setDraft("")
    await sendMessage(content, { context: pageContext })
  }

  function toggleOpen() {
    clearSendError()
    setIsOpen((current) => !current)
  }

  return (
    <div className="fixed bottom-6 right-6 z-50">
      {isOpen && (
        <div className="mb-3 flex h-[520px] w-[360px] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl">
          <div className="flex items-center justify-between bg-gradient-to-r from-indigo-600 to-indigo-500 px-4 py-3 text-white">
            <div>
              <p className="text-sm font-semibold">Copilot</p>
              <p className="text-xs text-indigo-100">{contextLabel(pageContext)}</p>
            </div>
            <button
              type="button"
              onClick={() => setIsOpen(false)}
              className="rounded-full p-1 text-indigo-100 hover:bg-white/10 hover:text-white"
              aria-label="Fermer le copilot"
            >
              <CloseIcon />
            </button>
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto px-3 py-3">
            {messages.length === 0 && <p className="text-xs text-slate-500">Bonjour ! Sur quoi puis-je t'aider ?</p>}
            {messages.map((message, index) => {
              const isUser = message.role === "user"
              return (
                <div key={`${message.role}-${index}`} className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
                  <div
                    className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm whitespace-pre-wrap ${
                      isUser ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-800"
                    }`}
                  >
                    {message.content}
                    <MessageSources message={message} />
                  </div>
                </div>
              )
            })}
            {isSending && <p className="text-xs text-slate-400">Le copilot réfléchit...</p>}
            {sendError && <p className="text-xs text-red-600">{sendError}</p>}
          </div>

          <form onSubmit={handleSubmit} className="flex items-center gap-2 border-t border-slate-200 p-2">
            <input
              type="text"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="Pose ta question..."
              disabled={isSending || !projectId}
              className="flex-1 rounded-full border border-slate-200 px-3 py-2 text-sm outline-none focus:border-indigo-400 disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={isSending || !draft.trim() || !projectId}
              className="flex h-9 w-9 items-center justify-center rounded-full bg-indigo-600 text-white hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
              aria-label="Envoyer"
            >
              <SendIcon />
            </button>
          </form>
        </div>
      )}

      <button
        type="button"
        onClick={toggleOpen}
        className="relative flex h-14 w-14 items-center justify-center rounded-full bg-indigo-600 text-white shadow-lg hover:bg-indigo-500"
        aria-label={isOpen ? "Fermer le copilot" : "Ouvrir le copilot"}
        aria-expanded={isOpen}
      >
        {isOpen ? <CloseIcon /> : <ChatIcon />}
      </button>
    </div>
  )
}

function ChatIcon() {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} className="h-6 w-6">
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M8.625 12a.375.375 0 1 1-.75 0 .375.375 0 0 1 .75 0Zm0 0H8.25m4.125 0a.375.375 0 1 1-.75 0 .375.375 0 0 1 .75 0Zm0 0H12m4.125 0a.375.375 0 1 1-.75 0 .375.375 0 0 1 .75 0Zm0 0h-.375M21 12c0 4.556-4.03 8.25-9 8.25a9.764 9.764 0 0 1-2.555-.337A5.972 5.972 0 0 1 5.41 20.97a5.969 5.969 0 0 1-.474-.065 4.48 4.48 0 0 0 .978-2.025c.09-.457-.133-.901-.467-1.226C3.93 16.178 3 14.189 3 12c0-4.556 4.03-8.25 9-8.25s9 3.693 9 8.25Z"
      />
    </svg>
  )
}

function CloseIcon() {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} className="h-5 w-5">
      <path strokeLinecap="round" strokeLinejoin="round" d="M6 18 18 6M6 6l12 12" />
    </svg>
  )
}

function SendIcon() {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} className="h-4 w-4">
      <path strokeLinecap="round" strokeLinejoin="round" d="M6 12 3.269 3.126A59.768 59.768 0 0 1 21.485 12 59.77 59.77 0 0 1 3.27 20.876L5.999 12Zm0 0h7.5" />
    </svg>
  )
}
