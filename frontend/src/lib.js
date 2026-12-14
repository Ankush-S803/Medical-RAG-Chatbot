const RAW_API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').trim().replace(/\/+$/, '')
// Accept "medibot-api.onrender.com" as well as a full URL.
export const API_URL = /^https?:\/\//.test(RAW_API_URL) ? RAW_API_URL : `https://${RAW_API_URL}`

const STORAGE_KEY = 'medibot.conversations.v1'
const THEME_KEY = 'medibot.theme'
const HISTORY_TURNS_SENT = 12

export const TOPICS = [
  { icon: '🩸', name: 'Diabetes', q: 'What are the different types of diabetes and how do they differ?' },
  { icon: '🫀', name: 'Hypertension', q: 'What causes high blood pressure and how is it treated?' },
  { icon: '🔴', name: 'Anemia', q: 'What is anemia and how is it treated?' },
  { icon: '🌬️', name: 'Asthma', q: 'What triggers asthma attacks and how are they managed?' },
  { icon: '🦴', name: 'Arthritis', q: 'What is the difference between osteoarthritis and rheumatoid arthritis?' },
  { icon: '🤧', name: 'Cold & Flu', q: 'How can I tell the difference between a cold and the flu?' },
  { icon: '💊', name: 'Ibuprofen', q: 'What are the common side effects of ibuprofen?' },
  { icon: '🌼', name: 'Allergies', q: 'What are common allergy symptoms and treatments?' },
  { icon: '🧠', name: 'Migraine', q: 'What are migraine triggers and treatment options?' },
  { icon: '🫁', name: 'Pneumonia', q: 'What are the symptoms of pneumonia?' },
  { icon: '💭', name: 'Depression', q: 'What are the signs of depression and how is it treated?' },
  { icon: '💧', name: 'UTI', q: 'What causes a urinary tract infection and how is it treated?' },
  { icon: '🧈', name: 'Cholesterol', q: 'What is the difference between LDL and HDL cholesterol?' },
  { icon: '🔥', name: 'GERD', q: 'What is GERD and how can acid reflux be managed?' },
  { icon: '🦋', name: 'Thyroid', q: 'What are the symptoms of hypothyroidism and hyperthyroidism?' },
  { icon: '🦵', name: 'Osteoporosis', q: 'How can osteoporosis be prevented?' },
  { icon: '⚡', name: 'Stroke', q: 'What are the warning signs of a stroke?' },
]

export const SUGGESTIONS = [
  { icon: '⚡', label: 'Warning signs', text: 'What are the warning signs of a stroke?' },
  { icon: '🩸', label: 'Symptoms', text: 'Explain the symptoms of Type 2 Diabetes' },
  { icon: '🫀', label: 'Causes', text: 'What causes high blood pressure?' },
  { icon: '💊', label: 'Medication', text: 'What are the common side effects of ibuprofen?' },
]

// Messages that may describe an emergency get a prominent call-for-help banner.
const EMERGENCY_RE =
  /\b(chest pain|can'?t breathe|cannot breathe|trouble breathing|difficulty breathing|unconscious|fainted|seizure|overdos|suicid|kill myself|self[- ]harm|severe bleeding|face drooping|slurred speech|anaphyla|throat (is )?(closing|swelling))\b/i

export const isEmergency = (text) => EMERGENCY_RE.test(text)

export const newId = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36)

export function newConversation() {
  return { id: newId(), title: 'New chat', messages: [], updatedAt: Date.now() }
}

export function loadConversations() {
  try {
    const list = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]')
    return Array.isArray(list) ? list : []
  } catch {
    return []
  }
}

export function saveConversations(list) {
  try {
    // Keep storage bounded: last 30 non-empty conversations.
    localStorage.setItem(STORAGE_KEY, JSON.stringify(list.filter((c) => c.messages.length).slice(0, 30)))
  } catch {
    /* storage full or disabled: chat still works for this session */
  }
}

export function loadTheme() {
  const saved = localStorage.getItem(THEME_KEY)
  if (saved === 'light' || saved === 'dark') return saved
  return window.matchMedia?.('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
}

export const saveTheme = (t) => localStorage.setItem(THEME_KEY, t)

export function titleFrom(question) {
  const t = question.replace(/\s+/g, ' ').trim()
  return t.length > 48 ? t.slice(0, 46) + '…' : t
}

export function historyFor(messages) {
  return messages
    .filter((m) => !m.isError && m.content)
    .slice(-HISTORY_TURNS_SENT)
    .map((m) => ({ role: m.role === 'user' ? 'user' : 'bot', content: m.content }))
}

export async function askBackend(question, history, signal) {
  const res = await fetch(`${API_URL}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, history }),
    signal,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    const detail = Array.isArray(err.detail) ? err.detail[0]?.msg : err.detail
    throw new Error(detail || `Server error (${res.status})`)
  }
  return res.json()
}

export async function fetchHealth(signal) {
  const res = await fetch(`${API_URL}/health`, { signal })
  if (!res.ok) throw new Error('unhealthy')
  return res.json()
}

// Turn "[1]" / "[2][3]" citations into links the markdown renderer can style.
export const linkCitations = (text) => text.replace(/\[(\d{1,2})\](?!\()/g, '[$1](#cite-$1)')

export const formatMs = (ms) => (ms == null ? '' : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`)

export function relativeTime(ts) {
  const s = (Date.now() - ts) / 1000
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)}m ago`
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`
  return new Date(ts).toLocaleDateString()
}
