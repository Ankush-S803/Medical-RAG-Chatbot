import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  AlertIcon,
  BookIcon,
  CheckIcon,
  ChevronIcon,
  ClockIcon,
  CloseIcon,
  CopyIcon,
  Logo,
  PhoneIcon,
  PlusIcon,
  RetryIcon,
  SearchIcon,
  SendIcon,
  ShieldIcon,
  StopIcon,
  ThumbDownIcon,
  ThumbUpIcon,
  TrashIcon,
} from './icons'
import { SUGGESTIONS, TOPICS, formatMs, isEmergency, linkCitations, relativeTime } from './lib'

/* ── Sidebar ─────────────────────────────────────────────────── */
export function Sidebar({ open, conversations, activeId, health, busy, onClose, onNew, onSelect, onDelete, onTopic }) {
  const history = conversations.filter((c) => c.messages.length)
  return (
    <>
      <div className={`scrim ${open ? 'show' : ''}`} onClick={onClose} />
      <aside className={`sidebar ${open ? 'open' : ''}`} aria-label="Conversations">
        <div className="sidebar-head">
          <div className="brand">
            <Logo size={34} />
            <div>
              <strong>MediBot</strong>
              <span>Medical RAG Assistant</span>
            </div>
          </div>
          <button className="icon-btn only-mobile" onClick={onClose} aria-label="Close menu">
            <CloseIcon />
          </button>
        </div>

        <button className="new-chat" onClick={onNew}>
          <PlusIcon /> New chat
        </button>

        <div className="sidebar-scroll">
          <SectionLabel>Recent</SectionLabel>
          {history.length === 0 ? (
            <p className="sidebar-empty">Your conversations are saved on this device.</p>
          ) : (
            <ul className="conv-list">
              {history.map((c) => (
                <li key={c.id} className={c.id === activeId ? 'active' : ''}>
                  <button className="conv-item" onClick={() => onSelect(c.id)} title={c.title}>
                    <span className="conv-title">{c.title}</span>
                    <span className="conv-time">{relativeTime(c.updatedAt)}</span>
                  </button>
                  <button className="conv-delete" onClick={() => onDelete(c.id)} aria-label={`Delete “${c.title}”`}>
                    <TrashIcon width={15} height={15} />
                  </button>
                </li>
              ))}
            </ul>
          )}

          <SectionLabel>Knowledge base</SectionLabel>
          <div className="topic-grid">
            {TOPICS.map((t) => (
              <button key={t.name} className="topic-chip" onClick={() => onTopic(t.q)} disabled={busy} title={t.q}>
                <span aria-hidden="true">{t.icon}</span>
                {t.name}
              </button>
            ))}
          </div>
        </div>

        <StatusCard health={health} />
      </aside>
    </>
  )
}

function SectionLabel({ children }) {
  return <div className="section-label">{children}</div>
}

function StatusCard({ health }) {
  const label = { online: 'Connected', offline: 'Backend offline', checking: 'Connecting…' }[health.state]
  return (
    <div className={`status-card ${health.state}`}>
      <div className="status-row">
        <span className="status-dot" />
        <strong>{label}</strong>
      </div>
      {health.state === 'online' ? (
        <dl className="status-meta">
          <dt>Embeddings</dt>
          <dd>{(health.embedding_model || '').split('/').pop()}</dd>
          <dt>LLM</dt>
          <dd>{health.llm}</dd>
          <dt>Indexed</dt>
          <dd>{health.chunks ?? '—'} chunks</dd>
        </dl>
      ) : health.state === 'offline' ? (
        <p className="status-help">
          Start it with <code>uvicorn main:app --port 8000</code> in <code>backend/</code>.
        </p>
      ) : null}
    </div>
  )
}

/* ── Welcome ─────────────────────────────────────────────────── */
export function Welcome({ onAsk, offline }) {
  return (
    <section className="welcome">
      <div className="welcome-logo">
        <Logo size={64} />
      </div>
      <h2>How can I help you today?</h2>
      <p className="welcome-lead">
        Ask about symptoms, conditions, medications and prevention. Every answer is drawn from a curated medical
        knowledge base, cites its sources, and is checked by an AI reviewer before you see it.
      </p>

      <div className="feature-row">
        <Feature icon={<BookIcon />} title="Cited sources" text="Numbered references you can open" />
        <Feature icon={<ShieldIcon />} title="Grounding check" text="Answers scored against the sources" />
        <Feature icon={<SearchIcon />} title="Follow-ups" text="Understands “what about its treatment?”" />
      </div>

      <div className="suggestions">
        {SUGGESTIONS.map((s) => (
          <button key={s.text} className="suggestion" onClick={() => onAsk(s.text)} disabled={offline}>
            <span className="suggestion-icon" aria-hidden="true">
              {s.icon}
            </span>
            <span className="suggestion-label">{s.label}</span>
            <span className="suggestion-text">{s.text}</span>
          </button>
        ))}
      </div>

      <div className="disclaimer">
        <AlertIcon width={16} height={16} />
        <span>
          MediBot provides general health information for education only. It is not a diagnosis or a substitute for
          professional medical advice. In an emergency, call your local emergency number.
        </span>
      </div>
    </section>
  )
}

function Feature({ icon, title, text }) {
  return (
    <div className="feature">
      <span className="feature-icon">{icon}</span>
      <div>
        <strong>{title}</strong>
        <span>{text}</span>
      </div>
    </div>
  )
}

/* ── Messages ────────────────────────────────────────────────── */
export function Message({ message, precededBy, canRetry, onRetry, onRate }) {
  if (message.role === 'user') {
    return (
      <div className="msg user">
        <div className="bubble user-bubble">{message.content}</div>
      </div>
    )
  }
  return (
    <BotMessage message={message} precededBy={precededBy} canRetry={canRetry} onRetry={onRetry} onRate={onRate} />
  )
}

function BotMessage({ message, precededBy, canRetry, onRetry, onRate }) {
  const [showSources, setShowSources] = useState(false)
  const [activeSource, setActiveSource] = useState(null)
  const [copied, setCopied] = useState(false)
  const sourceRefs = useRef({})
  const sources = message.sources || []
  const emergency = precededBy?.role === 'user' && isEmergency(precededBy.content)

  const openCitation = (n) => {
    if (!sources[n - 1]) return
    setShowSources(true)
    setActiveSource(n)
    setTimeout(() => sourceRefs.current[n]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 50)
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(message.content)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      /* clipboard blocked */
    }
  }

  return (
    <div className="msg bot">
      <div className="bot-avatar">
        <Logo size={30} />
      </div>
      <div className="bot-body">
        {emergency && <EmergencyBanner />}

        {message.rewrittenQuery && (
          <div className="rewrite-note">
            <SearchIcon width={13} height={13} />
            Searched for: <em>{message.rewrittenQuery}</em>
          </div>
        )}

        <div className={`bubble bot-bubble ${message.isError ? 'error' : ''}`}>
          {message.isError ? (
            <p>{message.content}</p>
          ) : (
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                a: ({ href, children }) => {
                  const m = href?.match(/^#cite-(\d+)$/)
                  if (m) {
                    const n = Number(m[1])
                    return (
                      <button
                        className={`cite ${sources[n - 1] ? '' : 'missing'}`}
                        onClick={() => openCitation(n)}
                        title={sources[n - 1]?.section || `Source ${n}`}
                      >
                        {n}
                      </button>
                    )
                  }
                  return (
                    <a href={href} target="_blank" rel="noreferrer">
                      {children}
                    </a>
                  )
                },
              }}
            >
              {linkCitations(message.content)}
            </ReactMarkdown>
          )}
        </div>

        {!message.isError && (
          <div className="meta-row">
            <EvaluationBadge evaluation={message.evaluation} hasSources={sources.length > 0} />
            {message.latency?.total != null && (
              <span className="chip subtle" title={latencyTitle(message.latency)}>
                <ClockIcon width={13} height={13} />
                {formatMs(message.latency.total)}
              </span>
            )}
            {sources.length > 0 && (
              <button className={`chip clickable ${showSources ? 'on' : ''}`} onClick={() => setShowSources((s) => !s)}>
                <BookIcon width={13} height={13} />
                {sources.length} source{sources.length > 1 ? 's' : ''}
                <ChevronIcon width={13} height={13} className={`chev ${showSources ? 'up' : ''}`} />
              </button>
            )}
            <div className="actions">
              <IconAction label={copied ? 'Copied' : 'Copy answer'} onClick={copy}>
                {copied ? <CheckIcon width={15} height={15} /> : <CopyIcon width={15} height={15} />}
              </IconAction>
              <IconAction label="Helpful" onClick={() => onRate('up')} active={message.rating === 'up'}>
                <ThumbUpIcon width={15} height={15} />
              </IconAction>
              <IconAction label="Not helpful" onClick={() => onRate('down')} active={message.rating === 'down'}>
                <ThumbDownIcon width={15} height={15} />
              </IconAction>
              {canRetry && (
                <IconAction label="Regenerate" onClick={onRetry}>
                  <RetryIcon width={15} height={15} />
                </IconAction>
              )}
            </div>
          </div>
        )}
        {message.isError && canRetry && (
          <button className="chip clickable retry-error" onClick={onRetry}>
            <RetryIcon width={13} height={13} /> Try again
          </button>
        )}

        {showSources && (
          <div className="sources">
            {sources.map((s, i) => (
              <div
                key={i}
                ref={(el) => (sourceRefs.current[i + 1] = el)}
                className={`source ${activeSource === i + 1 ? 'active' : ''}`}
              >
                <div className="source-head">
                  <span className="source-num">{i + 1}</span>
                  <span className="source-section">{s.section || s.source || 'Medical reference'}</span>
                  <RelevanceMeter score={s.score} />
                </div>
                <p className="source-text">{stripHeadings(s.content)}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

const stripHeadings = (text) => text.replace(/^#{1,6}\s+.*$/gm, '').replace(/\*\*/g, '').trim()

function latencyTitle(l) {
  const parts = [
    ['Rewrite', l.rewrite],
    ['Retrieval', l.retrieval],
    ['Generation', l.generation],
    ['Review', l.judge],
  ].filter(([, v]) => v != null && v > 0)
  return parts.map(([k, v]) => `${k}: ${formatMs(v)}`).join('\n')
}

function EvaluationBadge({ evaluation, hasSources }) {
  if (!evaluation) return null
  if (!hasSources) {
    return (
      <span className="chip warn" title="No sufficiently relevant passage was found, so MediBot did not answer from memory.">
        <AlertIcon width={13} height={13} /> Not in knowledge base
      </span>
    )
  }
  if (evaluation.grounding == null) return null
  const score = Math.min(evaluation.grounding, evaluation.relevance ?? 1)
  const pct = Math.round(score * 100)
  const revised = evaluation.attempts > 1 ? ` · revised ${evaluation.attempts - 1}×` : ''
  const title =
    `AI reviewer scores\nGrounding: ${Math.round(evaluation.grounding * 100)}%\n` +
    `Relevance: ${Math.round((evaluation.relevance ?? 0) * 100)}%\n` +
    `Pass mark: ${Math.round(evaluation.threshold * 100)}%\nAttempts: ${evaluation.attempts}`
  return evaluation.grounded ? (
    <span className="chip ok" title={title}>
      <ShieldIcon width={13} height={13} /> Verified {pct}%{revised}
    </span>
  ) : (
    <span className="chip warn" title={title}>
      <AlertIcon width={13} height={13} /> Low confidence {pct}% — double-check with a professional
    </span>
  )
}

function RelevanceMeter({ score }) {
  const pct = Math.round((score ?? 0) * 100)
  return (
    <span className="relevance" title={`Relevance ${pct}%`}>
      <span className="relevance-bar">
        <span style={{ width: `${pct}%` }} />
      </span>
      {pct}%
    </span>
  )
}

function IconAction({ label, onClick, active, children }) {
  return (
    <button className={`icon-action ${active ? 'active' : ''}`} onClick={onClick} aria-label={label} title={label}>
      {children}
    </button>
  )
}

function EmergencyBanner() {
  return (
    <div className="emergency" role="alert">
      <PhoneIcon width={18} height={18} />
      <div>
        <strong>If this is happening now, get help immediately.</strong>
        <span>
          Call your local emergency number (911 in the US, 112 in the EU and India, 999 in the UK). Don’t wait for an
          online answer.
        </span>
      </div>
    </div>
  )
}

export function ThinkingIndicator({ hasHistory }) {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const id = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(id)
  }, [])
  return (
    <div className="msg bot" aria-live="polite">
      <div className="bot-avatar">
        <Logo size={30} />
      </div>
      <div className="thinking">
        <div className="dots">
          <span />
          <span />
          <span />
        </div>
        <span>
          {hasHistory ? 'Reading the conversation, searching' : 'Searching'} medical references, drafting and
          verifying the answer…
        </span>
        {seconds >= 2 && <span className="thinking-time">{seconds}s</span>}
      </div>
    </div>
  )
}

/* ── Composer ────────────────────────────────────────────────── */
const MAX_LEN = 2000

export const Composer = forwardRef(function Composer({ onSend, onStop, loading, disabled }, ref) {
  const [value, setValue] = useState('')
  const textareaRef = useRef(null)
  useImperativeHandle(ref, () => ({ focus: () => textareaRef.current?.focus() }))

  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 180) + 'px'
  }, [value])

  const submit = () => {
    if (!value.trim() || loading || disabled) return
    onSend(value)
    setValue('')
  }

  return (
    <footer className="composer">
      <div className="composer-box">
        <textarea
          ref={textareaRef}
          id="chat-input"
          rows={1}
          value={value}
          maxLength={MAX_LEN}
          placeholder="Ask a medical question… (Shift + Enter for a new line)"
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              submit()
            }
          }}
          autoFocus
        />
        {loading ? (
          <button className="send-btn stop" onClick={onStop} aria-label="Stop generating" title="Stop">
            <StopIcon />
          </button>
        ) : (
          <button
            className="send-btn"
            id="send-button"
            onClick={submit}
            disabled={!value.trim() || disabled}
            aria-label="Send message"
            title="Send"
          >
            <SendIcon />
          </button>
        )}
      </div>
      <div className="composer-foot">
        <span>MediBot can make mistakes. Always consult a healthcare professional.</span>
        {value.length > MAX_LEN * 0.8 && (
          <span className="counter">
            {value.length}/{MAX_LEN}
          </span>
        )}
      </div>
    </footer>
  )
})
