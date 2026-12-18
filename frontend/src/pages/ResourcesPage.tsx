import { useCallback, useEffect, useMemo, useState } from 'react'
import { ArrowUpRight, BookOpen, Search } from 'lucide-react'
import { api } from '../services/api'
import type { Profile, Resource } from '../types'
import { Badge, Busy, Card, EmptyState, ErrorNotice, PageHeading } from '../components/common'

export function ResourcesPage({ profile }: { profile: Profile }) {
  const [resources, setResources] = useState<Resource[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [skill, setSkill] = useState('All skills')
  const [status, setStatus] = useState('Any status')
  const [type, setType] = useState('All types')
  const load = useCallback((signal?: AbortSignal) => api.resources(profile.profile_id, signal).then(setResources).catch((cause) => { if (!signal?.aborted) setError(cause.message) }).finally(() => { if (!signal?.aborted) setLoading(false) }), [profile.profile_id])
  useEffect(() => { const controller = new AbortController(); void load(controller.signal); return () => controller.abort() }, [load])
  const skills = useMemo(() => [...new Set(resources.map((item) => item.skill))].sort(), [resources])
  const types = useMemo(() => [...new Set(resources.map((item) => item.type || 'Resource'))].sort(), [resources])
  const filtered = resources.filter((item) => `${item.title} ${item.skill} ${item.provider ?? ''}`.toLowerCase().includes(query.toLowerCase()) &&
    (skill === 'All skills' || item.skill === skill) && (status === 'Any status' || item.roadmap_status === status) &&
    (type === 'All types' || (item.type || 'Resource') === type))
  if (loading) return <Busy />
  return <div className="page-stack"><PageHeading eyebrow="Curated for your direction" title="Learning resources" description="Browse verified catalog links related to your selected career." action={<Badge tone="primary">{resources.length} resources</Badge>} />
    <Card className="resource-filters"><label className="search-box"><Search size={17} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search title, skill, provider…" /></label><label>Skill<select value={skill} onChange={(event) => setSkill(event.target.value)}><option>All skills</option>{skills.map((item) => <option key={item}>{item}</option>)}</select></label><label>Roadmap status<select value={status} onChange={(event) => setStatus(event.target.value)}><option>Any status</option>{['not_started', 'in_progress', 'completed', 'not_in_roadmap'].map((item) => <option key={item} value={item}>{item.replaceAll('_', ' ')}</option>)}</select></label><label>Type<select value={type} onChange={(event) => setType(event.target.value)}><option>All types</option>{types.map((item) => <option key={item}>{item}</option>)}</select></label></Card>
    {error && <ErrorNotice message={error} onRetry={() => { setError(''); setLoading(true); void load() }} />}{!error && filtered.length === 0 ? <EmptyState title="No resources match those filters" description="Try a broader search or choose a different skill or status." /> : <div className="resource-grid">{filtered.map((item) => <Card className="resource-card" key={`${item.skill}-${item.url}`}><div className="resource-card-top"><span className="provider-mark">{(item.provider || 'Resource').slice(0, 1).toUpperCase()}</span><Badge tone={item.roadmap_status === 'completed' ? 'success' : item.roadmap_status === 'not_in_roadmap' ? 'neutral' : 'primary'}>{item.roadmap_status.replaceAll('_', ' ')}</Badge></div><p className="eyebrow">{item.skill}</p><h2>{item.title}</h2>{item.description && <p className="resource-description">{item.description}</p>}<div className="resource-meta"><span><BookOpen size={14} /> {item.provider || 'Provider not specified'}</span><span>{item.type || 'Resource'} · {item.difficulty || 'Level not specified'}</span></div><a className="button button-outline resource-open" href={item.url} target="_blank" rel="noopener noreferrer">Open resource <ArrowUpRight size={15} /></a></Card>)}</div>}
    <p className="disclaimer">Catalog details only. Ratings, prices, durations, and credentials are not inferred.</p>
  </div>
}
