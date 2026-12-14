import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import './App.css'
import {
  askBackend,
  fetchHealth,
  historyFor,
  loadConversations,
  loadTheme,
  newConversation,
  newId,
  saveConversations,
  saveTheme,
  titleFrom,
} from './lib'
import { Composer, Message, Sidebar, ThinkingIndicator, Welcome } from './components'
import { MenuIcon, MoonIcon, SunIcon } from './icons'

export default function App() {
  const [conversations, setConversations] = useState(() => {
    const saved = loadConversations()
    return saved.length ? saved : [newConversation()]
  })
  const [activeId, setActiveId] = useState(() => conversations[0].id)
  const [pending, setPending] = useState(null) // { convId, controller }
  const [theme, setTheme] = useState(loadTheme)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [health, setHealth] = useState({ state: 'checking' })
  const scrollRef = useRef(null)
  const composerRef = useRef(null)

  const active = conversations.find((c) => c.id === activeId) || conversations[0]
  const isLoading = pending?.convId === active.id

  // ── Persistence & theme ─────────────────────────────────────
  useEffect(() => saveConversations(conversations), [conversations])
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    saveTheme(theme)
  }, [theme])

  // ── Backend health polling ─────────────────────────────────
  useEffect(() => {
    let cancelled = false
    const check = async () => {
      try {
        const info = await fetchHealth(AbortSignal.timeout?.(5000))
        if (!cancelled) setHealth({ state: 'online', ...info })
      } catch {
        if (!cancelled) setHealth({ state: 'offline' })
      }
    }
    check()
    const id = setInterval(check, 30000)
    return () => {
      cancelled = true
      clearInterval(id)
    }
  }, [])

  // ── Auto-scroll ────────────────────────────────────────────
  useEffect(() => {
    const el = scrollRef.current
    if (!el) return
    if (!active.messages.length && !isLoading) el.scrollTo({ top: 0 })
    else el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  }, [active.messages.length, isLoading, activeId])

  const updateConversation = useCallback((id, fn) => {
    setConversations((list) =>
      list
        .map((c) => (c.id === id ? { ...fn(c), updatedAt: Date.now() } : c))
        .sort((a, b) => b.updatedAt - a.updatedAt),
    )
  }, [])

  // ── Sending ────────────────────────────────────────────────
  const ask = useCallback(
    async (question, convId, priorMessages) => {
      const controller = new AbortController()
      let timedOut = false
      // A sleeping free Render instance can take ~1 minute to wake up.
      const timer = setTimeout(() => {
        timedOut = true
        controller.abort()
      }, 120000)
      setPending({ convId, controller })
      try {
        const data = await askBackend(question, historyFor(priorMessages), controller.signal)
        updateConversation(convId, (c) => ({
          ...c,
          messages: [
            ...c.messages,
            {
              id: newId(),
              role: 'bot',
              content: data.answer,
              sources: data.sources || [],
              evaluation: data.evaluation,
              rewrittenQuery: data.rewritten_query,
              latency: data.latency_ms,
            },
          ],
        }))
      } catch (err) {
        const aborted = err.name === 'AbortError'
        updateConversation(convId, (c) => ({
          ...c,
          messages: [
            ...c.messages,
            {
              id: newId(),
              role: 'bot',
              isError: true,
              content: timedOut
                ? 'The server took too long to respond. If it was asleep, it should be awake now, so please try again.'
                : aborted
                ? 'Stopped. Ask again whenever you are ready.'
                : err instanceof TypeError
                  ? 'I can’t reach the MediBot server. It may be starting up; please try again in a moment.'
                  : `Sorry, something went wrong: ${err.message}`,
            },
          ],
        }))
      } finally {
        clearTimeout(timer)
        setPending(null)
        composerRef.current?.focus()
      }
    },
    [updateConversation],
  )

  const send = useCallback(
    (text) => {
      const question = text.trim()
      if (!question || pending) return
      const prior = active.messages
      updateConversation(active.id, (c) => ({
        ...c,
        title: c.messages.length ? c.title : titleFrom(question),
        messages: [...c.messages, { id: newId(), role: 'user', content: question }],
      }))
      setSidebarOpen(false)
      ask(question, active.id, prior)
    },
    [active, pending, ask, updateConversation],
  )

  const retry = useCallback(
    (botIndex) => {
      if (pending) return
      const msgs = active.messages
      const userIndex = msgs.slice(0, botIndex).findLastIndex((m) => m.role === 'user')
      if (userIndex < 0) return
      const kept = msgs.slice(0, botIndex)
      updateConversation(active.id, (c) => ({ ...c, messages: kept }))
      ask(msgs[userIndex].content, active.id, msgs.slice(0, userIndex))
    },
    [active, pending, ask, updateConversation],
  )

  const rate = useCallback(
    (msgId, value) =>
      updateConversation(active.id, (c) => ({
        ...c,
        messages: c.messages.map((m) => (m.id === msgId ? { ...m, rating: m.rating === value ? null : value } : m)),
      })),
    [active.id, updateConversation],
  )

  // ── Conversations ──────────────────────────────────────────
  const startNewChat = () => {
    if (!active.messages.length) return setSidebarOpen(false)
    const conv = newConversation()
    setConversations((list) => [conv, ...list])
    setActiveId(conv.id)
    setSidebarOpen(false)
    setTimeout(() => composerRef.current?.focus(), 0)
  }

  const deleteConversation = (id) => {
    if (pending?.convId === id) pending.controller.abort()
    setConversations((list) => {
      const rest = list.filter((c) => c.id !== id)
      const next = rest.length ? rest : [newConversation()]
      if (id === activeId) setActiveId(next[0].id)
      return next
    })
  }

  const lastBotIndex = useMemo(() => active.messages.findLastIndex((m) => m.role === 'bot'), [active.messages])

  return (
    <div className="app">
      <Sidebar
        open={sidebarOpen}
        conversations={conversations}
        activeId={active.id}
        health={health}
        onClose={() => setSidebarOpen(false)}
        onNew={startNewChat}
        onSelect={(id) => {
          setActiveId(id)
          setSidebarOpen(false)
        }}
        onDelete={deleteConversation}
        onTopic={send}
        busy={!!pending}
      />

      <div className="main">
        <header className="topbar">
          <button className="icon-btn only-mobile" onClick={() => setSidebarOpen(true)} aria-label="Open menu">
            <MenuIcon />
          </button>
          <div className="topbar-title">
            <h1>{active.messages.length ? active.title : 'MediBot'}</h1>
            <span className="topbar-sub">
              Answers from a curated medical knowledge base · verified by an AI reviewer
            </span>
          </div>
          <button
            className="icon-btn"
            onClick={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
            aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            title="Toggle theme"
          >
            {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
          </button>
        </header>

        <main className="chat-area" ref={scrollRef}>
          <div className="chat-inner">
            {active.messages.length === 0 && !isLoading ? (
              <Welcome onAsk={send} offline={health.state === 'offline'} />
            ) : (
              <>
                {active.messages.map((msg, i) => (
                  <Message
                    key={msg.id || i}
                    message={msg}
                    precededBy={active.messages[i - 1]}
                    canRetry={msg.role === 'bot' && i === lastBotIndex && !pending}
                    onRetry={() => retry(i)}
                    onRate={(v) => rate(msg.id, v)}
                  />
                ))}
                {isLoading && <ThinkingIndicator hasHistory={active.messages.length > 1} />}
              </>
            )}
          </div>
        </main>

        <Composer
          ref={composerRef}
          onSend={send}
          onStop={() => pending?.controller.abort()}
          loading={isLoading}
          disabled={!!pending && !isLoading}
        />
      </div>
    </div>
  )
}
