import { useCallback, useEffect, useState, type CSSProperties, type ReactNode } from 'react'
import { Check, CircleDashed, Clock3, GraduationCap, Target } from 'lucide-react'
import { api } from '../services/api'
import type { DashboardData, Profile } from '../types'
import { Badge, Busy, Card, ErrorNotice, PageHeading, ProgressBar } from '../components/common'

type SkillRecord = { skill: string; status: string; confirmed_acquired: boolean; updated_at: string }

export function ProgressPage({ profile }: { profile: Profile }) {
  const [summary, setSummary] = useState<DashboardData | null>(null)
  const [records, setRecords] = useState<SkillRecord[]>([])
  const [error, setError] = useState('')
  const load = useCallback((signal?: AbortSignal) => Promise.all([api.dashboard(profile.profile_id, signal), api.skillProgress(profile.profile_id, signal)]).then(([dashboard, progress]) => { setSummary(dashboard); setRecords(progress) }).catch((cause) => { if (!signal?.aborted) setError(cause.message) }), [profile.profile_id])
  useEffect(() => { const controller = new AbortController(); void load(controller.signal); return () => controller.abort() }, [load])
  if (error) return <ErrorNotice message={error} onRetry={() => { setError(''); void load() }} />
  if (!summary) return <Busy />
  const steps = summary.roadmap?.steps ?? []
  const completed = steps.filter((step) => step.status === 'completed')
  const inProgress = steps.filter((step) => step.status === 'in_progress')
  const remaining = steps.filter((step) => step.status === 'not_started')
  const percent = steps.length ? completed.length / steps.length * 100 : 0
  const confirmed = records.filter((item) => item.confirmed_acquired)
  return <div className="page-stack"><PageHeading eyebrow="Small steps add up" title="My progress" description="Your saved learning activity and confirmed skills, all in one view." />
    <div className="progress-hero-grid"><Card className="progress-ring-card"><div className="progress-ring" style={{ '--ring-progress': `${percent * 3.6}deg` } as CSSProperties}><div><strong>{percent.toFixed(0)}%</strong><small>complete</small></div></div><div><p className="eyebrow">Active roadmap progress</p><h2>{completed.length} of {steps.length} steps complete</h2><p>Only steps you mark complete count toward this progress.</p></div></Card><div className="metric-grid progress-metrics"><MiniMetric icon={<Check />} title="Completed" count={completed.length} tone="primary" /><MiniMetric icon={<Clock3 />} title="In progress" count={inProgress.length} tone="primary" /><MiniMetric icon={<CircleDashed />} title="Remaining" count={remaining.length} tone="gray" /></div></div>
    <Card><div className="card-title-row"><div><h2>Learning step status</h2><p>Roadmap activity is separate from skills in your profile.</p></div><Badge>{steps.length} total steps</Badge></div><ProgressBar value={percent} label={`${completed.length} complete · ${inProgress.length} in progress · ${remaining.length} to start`} />{steps.length === 0 ? <div className="empty-inline">No active learning roadmap is saved yet.</div> : <div className="status-columns"><StatusGroup title="Completed" items={completed.map((step) => step.skill)} tone="success" /><StatusGroup title="In progress" items={inProgress.map((step) => step.skill)} tone="primary" /><StatusGroup title="To start" items={remaining.map((step) => step.skill)} tone="neutral" /></div>}</Card>
    <div className="dashboard-grid"><Card><div className="card-title-row"><div><h2>Current profile skills</h2><p>Skills you have entered in your profile.</p></div><Target size={19} /></div><div className="skill-tags">{profile.current_skills.length ? profile.current_skills.map((skill) => <Badge tone="primary" key={skill}>{skill}</Badge>) : <span className="muted-copy">No skills have been added yet.</span>}</div></Card><Card><div className="card-title-row"><div><h2>Confirmed acquired skills</h2><p>Skills you explicitly confirmed learning.</p></div><GraduationCap size={20} /></div>{confirmed.length ? <div className="confirmed-list">{confirmed.map((item) => <span key={item.skill}><Check size={15} />{item.skill}</span>)}</div> : <p className="muted-copy">No independent skill confirmations are saved.</p>}</Card></div>
    <Card className="coverage-strip"><div><p className="eyebrow">Curated skill coverage</p><h2>{summary.coverage.match_percentage.toFixed(1)}%</h2><p>Profile skills compared with the selected career starter list.</p></div><div className="coverage-mark"><Target size={28} /></div></Card>
    <p className="disclaimer">Roadmap completion is learner-reported progress. Curated coverage is not a measure of competence or employability.</p>
  </div>
}

function MiniMetric({ icon, title, count, tone }: { icon: ReactNode; title: string; count: number; tone: string }) { return <Card className="mini-metric"><span className={`metric-icon icon-${tone}`}>{icon}</span><small>{title}</small><strong>{count}</strong></Card> }
function StatusGroup({ title, items, tone }: { title: string; items: string[]; tone: string }) { return <div className="status-group"><h3><span className={`status-indicator status-${tone}`} />{title}<Badge>{items.length}</Badge></h3>{items.length ? items.map((item) => <div className="status-skill" key={item}>{item}</div>) : <small className="muted-copy">No skills in this group.</small>}</div> }
