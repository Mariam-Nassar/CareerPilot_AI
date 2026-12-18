import { useCallback, useEffect, useState } from 'react'
import { ArrowRight, CheckCircle2, Circle, CircleCheck, ExternalLink, LockKeyhole } from 'lucide-react'
import { api } from '../services/api'
import type { Profile, Roadmap } from '../types'
import { Badge, Busy, Card, EmptyState, ErrorNotice, PageHeading, ProgressBar } from '../components/common'

export function RoadmapPage({ profile }: { profile: Profile }) {
  const [roadmap, setRoadmap] = useState<Roadmap | null>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState<string | null>(null)
  const [saved, setSaved] = useState('')
  const load = useCallback((signal?: AbortSignal) => api.roadmap(profile.profile_id, signal).then(setRoadmap).catch((cause) => { if (!signal?.aborted) setError(cause.message) }), [profile.profile_id])
  useEffect(() => { const controller = new AbortController(); void load(controller.signal); return () => controller.abort() }, [load])
  if (error && !roadmap) return <ErrorNotice message={error} onRetry={() => { setError(''); void load() }} />
  if (roadmap === null && !error) return <Busy />
  if (!roadmap) return <div className="page-stack"><PageHeading eyebrow="Your learning plan" title="My roadmap" /><EmptyState title="Your roadmap is ready to begin" description="Run a skill analysis to create your first prerequisite-aware learning sequence." /></div>
  const completed = roadmap.steps.filter((step) => step.status === 'completed').length
  const next = roadmap.steps.find((step) => step.status !== 'completed')
  const update = async (skill: string, nextStatus: string, confirm: boolean) => {
    setSaving(skill); setError(''); setSaved('')
    try { const result = await api.updateProgress(profile.profile_id, skill, nextStatus, confirm); setRoadmap(result.roadmap); setSaved(`${skill} progress saved.`) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Progress could not be saved.') }
    finally { setSaving(null) }
  }
  return <div className="page-stack"><PageHeading eyebrow="A path you can follow" title="My roadmap" description={`${roadmap.target_career} · ${roadmap.steps.length} learning steps`} action={<Badge tone="primary">{roadmap.coverage_percent.toFixed(1)}% skill coverage</Badge>} />
    <Card className="roadmap-progress"><div className="card-title-row"><div><h2>Your momentum</h2><p>{completed} of {roadmap.steps.length} steps completed</p></div><strong>{roadmap.steps.length ? Math.round(completed / roadmap.steps.length * 100) : 100}%</strong></div><ProgressBar value={roadmap.steps.length ? completed / roadmap.steps.length * 100 : 100} /></Card>
    {next && <div className="notice notice-info"><SparkleIcon /> <span><strong>Next up: {next.skill}</strong> · follow the roadmap order and check prerequisites before you begin.</span></div>}
    {error && <ErrorNotice message={error} />}{saved && <div className="notice notice-success">{saved}</div>}
    {roadmap.steps.length ? <div className="roadmap-timeline">{roadmap.steps.map((step, index) => <article className={`timeline-step ${step === next ? 'timeline-next' : ''}`} key={step.skill}><div className="timeline-rail"><span className={`timeline-node node-${step.status}`}>{step.status === 'completed' ? <CheckCircle2 size={19} /> : step.status === 'in_progress' ? <CircleCheck size={19} /> : <Circle size={19} />}</span>{index < roadmap.steps.length - 1 && <i />}</div><Card className="roadmap-step-card"><div className="card-title-row"><div><p className="eyebrow">Step {step.step_number}{step === next ? ' · NEXT ELIGIBLE' : ''}</p><h2>{step.skill}</h2></div><div className="badge-stack"><Badge tone={step.priority === 'high' ? 'warning' : 'neutral'}>{step.priority} priority</Badge><Badge tone={step.status === 'completed' ? 'success' : step.status === 'in_progress' ? 'primary' : 'neutral'}>{step.status.replace('_', ' ')}</Badge></div></div><details className="step-details"><summary>Learning details and prerequisites <ArrowRight size={14} /></summary><div className="step-detail-grid"><div><strong>Learning objective</strong><p>{step.objective}</p></div><div><strong>Practice activity</strong><p>{step.practice_activity}</p></div></div><div className="prereq-list"><strong><LockKeyhole size={14} /> Prerequisites</strong>{step.prerequisites.length ? step.prerequisites.map((item) => <span key={item}>{profile.current_skills.some((skill) => skill.toLowerCase() === item.toLowerCase()) ? 'In current profile' : roadmap.steps.some((candidate) => candidate.skill === item && candidate.status === 'completed') ? 'Completed roadmap step' : 'Planned or not recorded'} · {item}</span>) : <small>No prerequisite is listed.</small>}</div>{step.resources.map((resource) => <a className="resource-inline" key={resource.url} href={resource.url} target="_blank" rel="noopener noreferrer">{resource.title} <ExternalLink size={14} /></a>)}</details><div className="step-progress-controls"><label>Status<select value={step.status} disabled={saving === step.skill} onChange={(event) => update(step.skill, event.target.value, false)}><option value="not_started">Not started</option><option value="in_progress">In progress</option><option value="completed">Completed</option></select></label>{step.status === 'completed' && <label className="confirm-skill"><input type="checkbox" onChange={(event) => event.target.checked && update(step.skill, 'completed', true)} /> I independently acquired this skill</label>}{saving === step.skill && <span className="muted-copy">Saving…</span>}</div></Card></article>)}</div> : <EmptyState title="No missing skills in this starter list" description="Your current profile already covers the listed skills." />}
  </div>
}

function SparkleIcon() { return <ArrowRight size={17} /> }
