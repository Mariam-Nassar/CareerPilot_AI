import { useEffect, useRef, useState } from 'react'
import { ArrowUp, BookOpen, Bot, ChevronDown, CircleHelp, LoaderCircle, Plus, ShieldCheck, Sparkles, UserRound } from 'lucide-react'
import { api } from '../services/api'
import type { ChatMessage, Citation, Profile } from '../types'
import { Badge, Busy, ErrorNotice, PageHeading } from '../components/common'
import { MarkdownContent } from '../components/MarkdownContent'

const suggestions = [
  'What should I learn next based on my progress?',
  'Why should I learn Machine Learning before Deep Learning?',
  'What statistics topics should I study first?',
]

export function AdvisorPage({ profile }: { profile: Profile }) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [citations, setCitations] = useState<Citation[]>([])
  const [execution, setExecution] = useState<Awaited<ReturnType<typeof api.history>>['execution']>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const endRef = useRef<HTMLDivElement>(null)
  const chatBusy = useRef(false)
  const chatController = useRef<AbortController | null>(null)
  const load = () => { setLoading(true); setError(''); api.history(profile.profile_id).then((result) => { setMessages(result.messages); setExecution(result.execution); setCitations([]) }).catch((cause) => setError(cause.message)).finally(() => setLoading(false)) }
  useEffect(() => {
    const controller = new AbortController()
    api.history(profile.profile_id, controller.signal).then((result) => {
      if (!controller.signal.aborted) { setMessages(result.messages); setExecution(result.execution); setCitations([]) }
    }).catch((cause) => { if (!controller.signal.aborted) setError(cause.message) }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => { controller.abort(); chatController.current?.abort() }
  }, [profile.profile_id])
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [messages, busy])
  const submit = async (text = draft) => {
    const message = text.trim()
    if (!message || chatBusy.current) return
    chatBusy.current = true
    const controller = new AbortController()
    chatController.current = controller
    setBusy(true); setError(''); setDraft(''); setCitations([])
    setMessages((current) => [...current, { role: 'user', content: message }])
    try {
      const response = await api.chat(profile.profile_id, message, controller.signal)
      setMessages(response.history); setCitations(response.citations); setExecution(response.execution ?? null)
    } catch (cause) {
      if (controller.signal.aborted) return
      setError(cause instanceof Error ? cause.message : 'The advisor could not complete your request.')
      setMessages((current) => current.filter((item, index) => !(item.role === 'user' && index === current.length - 1 && item.content === message)))
      setDraft(message)
    } finally { chatBusy.current = false; chatController.current = null; if (!controller.signal.aborted) setBusy(false) }
  }
  if (loading) return <Busy label="Restoring your conversation…" />
  return <div className="advisor-page"><PageHeading eyebrow="Your learning companion" title="AI Career Advisor" description={`Grounded guidance for your ${profile.target_career} learning journey.`} action={<Badge tone="primary"><ShieldCheck size={13} /> Profile-aware</Badge>} />
    <section className="chat-panel"><div className="chat-header"><div className="advisor-avatar"><Bot size={19} /></div><div><strong>Pathfinders Advisor</strong><small>Career learning support · Sources shown when retrieved</small></div><span className="online-dot" title="Local app ready" /></div>
      <div className="chat-messages">{messages.length === 0 ? <div className="welcome-chat"><div className="welcome-spark"><Sparkles size={23} /></div><h2>What would you like to learn next?</h2><p>I can help you understand your roadmap, explore skill gaps, or answer a career learning question with curated sources.</p><div className="suggestion-grid">{suggestions.map((prompt) => <button key={prompt} disabled={busy} onClick={() => submit(prompt)}>{prompt}<ArrowUp size={14} /></button>)}</div></div> : messages.map((message, index) => <article className={`chat-message message-${message.role}`} key={`${index}-${message.role}`}><span className={`message-avatar ${message.role === 'assistant' ? 'assistant-avatar' : ''}`}>{message.role === 'assistant' ? <Bot size={16} /> : <UserRound size={16} />}</span><div className="message-content"><small>{message.role === 'assistant' ? 'Pathfinders Advisor' : 'You'}</small><MarkdownContent content={message.content} trustedSources={index === messages.length - 1 && message.role === 'assistant' ? citations : []} />{index === messages.length - 1 && message.role === 'assistant' && citations.length > 0 && <div className="citation-section"><p><BookOpen size={14} /> Retrieved from this answer</p>{citations.map((source) => <a className="citation-card" key={source.url} href={source.url} target="_blank" rel="noopener noreferrer"><span><strong>{source.title}</strong><small>{source.source_name}</small></span><ArrowUp size={14} /></a>)}</div>}</div></article>)}
        {busy && <article className="chat-message message-assistant"><span className="message-avatar assistant-avatar"><Bot size={16} /></span><div className="message-content"><small>Pathfinders Advisor</small><div className="thinking"><LoaderCircle className="spin" size={16} /> Checking your saved progress and curated learning sources…</div></div></article>}<div ref={endRef} /></div>
      {error && <div className="chat-error"><ErrorNotice message={error} onRetry={load} /></div>}
      <form className="chat-composer" onSubmit={(event) => { event.preventDefault(); void submit() }}><textarea value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); void submit() } }} placeholder="Ask about your career path or next learning step…" maxLength={4000} aria-label="Message the Pathfinders Advisor" disabled={busy} /><div className="composer-tools"><span><CircleHelp size={14} /> AI answers can be wrong. Check important details.</span><button className="send-button" type="submit" disabled={!draft.trim() || busy} aria-label="Send message"><ArrowUp size={18} /></button></div></form>
    </section>
    {execution && <details className="execution-disclosure"><summary><span><ActivityIcon /> Agent execution details</span><span className="disclosure-summary">{execution.events.length} recorded events <ChevronDown size={15} /></span></summary><div className="execution-details"><div><strong>Supervisor</strong><Badge tone="success">Pathfinders Advisor</Badge></div><div><strong>Selected specialists</strong><span>{[...new Set(execution.events.filter((event) => event.event === 'specialist_selected').map((event) => event.specialist?.replaceAll('_', ' ')))].join(', ') || 'No specialist delegated'}</span></div><div><strong>Tools recorded</strong><span>{[...new Set(execution.events.filter((event) => event.event === 'tool_completed').map((event) => event.tool_name))].filter(Boolean).join(', ') || 'No tool event recorded'}</span></div><div><strong>Status</strong><span>{execution.status} · {execution.retry_count} retries</span></div></div></details>}
    <p className="disclaimer"><ShieldCheck size={14} /> Completed conversation turns are saved to this local profile. Hidden reasoning and credentials are not shown.</p>
  </div>
}

function ActivityIcon() { return <Plus size={15} /> }
