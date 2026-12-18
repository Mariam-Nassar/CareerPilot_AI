import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Activity, ArrowRight, BookOpen, CheckCircle2, CircleHelp, Compass, GraduationCap, Sparkles, Target } from 'lucide-react'
import { Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../services/api'
import type { DashboardData, PageKey, Profile } from '../types'
import { Badge, Busy, Card, EmptyState, ErrorNotice, PageHeading, ProgressBar } from '../components/common'

export function OverviewPage({ profile, onNavigate }: { profile: Profile; onNavigate: (page: PageKey) => void }) {
  const [data, setData] = useState<DashboardData | null>(null)
  const [error, setError] = useState('')
  const load = useCallback((signal?: AbortSignal) => api.dashboard(profile.profile_id, signal).then(setData).catch((cause) => { if (!signal?.aborted) setError(cause.message) }), [profile.profile_id])
  useEffect(() => { const controller = new AbortController(); void load(controller.signal); return () => controller.abort() }, [load])
  if (error) return <ErrorNotice message={error} onRetry={() => { setError(''); void load() }} />
  if (!data) return <Busy />
  const rec = Object.fromEntries(data.recommendation.split('\n').map((line) => {
    const split = line.indexOf(':')
    return split < 0 ? ['', ''] : [line.slice(0, split), line.slice(split + 1).trim()]
  }))
  const matched = data.analysis.matched_skills.length
  const missing = data.analysis.missing_skills.length
  const chartData = [{ name: 'Matched', value: matched }, { name: 'To learn', value: missing }]
  const roadmap = data.roadmap
  const stepData = [
    { name: 'Done', steps: data.step_counts.completed },
    { name: 'In progress', steps: data.step_counts.in_progress },
    { name: 'To start', steps: data.step_counts.not_started },
  ]
  return <div className="page-stack">
    <PageHeading eyebrow="Your workspace" title={`Welcome back`} description={`${profile.target_career} · ${titleCase(profile.experience_level)} level`} action={<span className="goal-chip"><Target size={15} /> Your career goal</span>} />
    <div className="metric-grid"> <Metric icon={<Compass />} label="Skill coverage" value={`${data.coverage.match_percentage.toFixed(1)}%`} note="Curated starter list" tone="primary" /><Metric icon={<CheckCircle2 />} label="Matched skills" value={`${matched}`} note="In your current profile" tone="primary" /><Metric icon={<BookOpen />} label="Skills to explore" value={`${missing}`} note="From this career list" tone="amber" /><Metric icon={<GraduationCap />} label="Roadmap complete" value={`${data.progress.percent.toFixed(1)}%`} note={`${data.progress.completed} of ${data.progress.total} steps`} tone="accent" /></div>
    <div className="dashboard-grid"><Card className="chart-card"><CardTitle title="Skill coverage" note="Coverage of the curated career starter list" /><div className="donut-wrap"><ResponsiveContainer width="100%" height={220}><PieChart><Pie data={chartData} dataKey="value" nameKey="name" innerRadius={67} outerRadius={88} paddingAngle={4} stroke="none">{chartData.map((entry, index) => <Cell key={entry.name} fill={index === 0 ? 'var(--chart-match)' : 'var(--chart-remaining)'} />)}</Pie><Tooltip contentStyle={{ backgroundColor: "var(--surface)", borderColor: "var(--border)", color: "var(--text)" }} labelStyle={{ color: "var(--text)" }} itemStyle={{ color: "var(--text)" }} /></PieChart></ResponsiveContainer><div className="donut-center"><strong>{data.coverage.match_percentage.toFixed(0)}%</strong><small>covered</small></div></div><div className="legend-row"><span><i className="legend-dot matched-dot" />Matched <b>{matched}</b></span><span><i className="legend-dot gray-dot" />To learn <b>{missing}</b></span></div><p className="chart-footnote">A learning guide, not a measure of employability or professional competence.</p></Card>
      <Card className="chart-card"><CardTitle title="Roadmap progress" note="Learner-reported progress on your active plan" />{roadmap?.steps.length ? <><ResponsiveContainer width="100%" height={218}><BarChart data={stepData} layout="vertical" margin={{ left: 14, right: 14, top: 12, bottom: 12 }}><XAxis type="number" allowDecimals={false} hide /><YAxis type="category" dataKey="name" axisLine={false} tickLine={false} width={86} tick={{ fill: "var(--muted)" }} /><Tooltip contentStyle={{ backgroundColor: "var(--surface)", borderColor: "var(--border)", color: "var(--text)" }} labelStyle={{ color: "var(--text)" }} itemStyle={{ color: "var(--text)" }} cursor={{ fill: "var(--elevated)" }} /><Bar dataKey="steps" radius={[0, 7, 7, 0]} barSize={18}><Cell fill="var(--chart-match)" /><Cell fill="var(--chart-progress)" /><Cell fill="var(--chart-remaining)" /></Bar></BarChart></ResponsiveContainer><ProgressBar value={data.progress.percent} label={`${data.progress.completed} of ${data.progress.total} learning steps`} /></> : <EmptyState title="Your roadmap starts here" description="Run a skill analysis to generate an ordered learning plan." action={<button className="text-action" onClick={() => onNavigate('analysis')}>Explore skill analysis <ArrowRight size={15} /></button>} />}</Card>
    </div>
    <div className="dashboard-grid bottom-grid"><Card className="recommend-card"><div className="card-title-row"><span className="recommend-icon"><Sparkles size={18} /></span><div><p className="eyebrow">A good next step</p><h2>{rec['Recommended next skill']?.replace(/\.$/, '') || 'Keep exploring'}</h2></div><Badge tone="primary">Recommended</Badge></div><p>{rec.Why || data.recommendation}</p>{rec['Learning objective'] && <div className="objective-box"><strong>Learning objective</strong><span>{rec['Learning objective']}</span></div>}{rec['Saved resource'] && <a className="inline-link" href={rec['Saved resource'].match(/https:\/\/\S+/)?.[0]} target="_blank" rel="noreferrer">{rec['Saved resource'].split(' — ')[0].replace(/\s*https:\/\/\S+/, '')} <ArrowRight size={15} /></a>}<button className="button button-primary" onClick={() => onNavigate('roadmap')} disabled={!roadmap?.steps.length}>Continue learning <ArrowRight size={16} /></button></Card>
      <Card><CardTitle title="Your roadmap preview" action={<button className="text-action" onClick={() => onNavigate('roadmap')}>View all <ArrowRight size={15} /></button>} />{roadmap?.steps.length ? <div className="preview-list">{roadmap.steps.slice(0, 4).map((step) => <div className="preview-step" key={step.skill}><span className={`step-dot step-${step.status}`} /> <div><strong>{step.skill}</strong><small>Step {step.step_number} · {step.priority} priority</small></div><Badge tone={step.status === 'completed' ? 'success' : step.status === 'in_progress' ? 'primary' : 'neutral'}>{step.status.replace('_', ' ')}</Badge></div>)}</div> : <EmptyState title="No saved steps yet" description="Create your first roadmap from Skill Analysis." />}</Card></div>
    <div className="quick-actions"><span><Activity size={17} /> Quick actions</span><button onClick={() => onNavigate('analysis')}>Review skill gaps <ArrowRight size={14} /></button><button onClick={() => onNavigate('resources')}>Browse learning resources <ArrowRight size={14} /></button><button onClick={() => onNavigate('advisor')}>Ask the AI advisor <ArrowRight size={14} /></button></div>
    <p className="disclaimer"><CircleHelp size={14} /> Career skill lists are curated learning starters. They do not guarantee employment or replace professional advice.</p>
  </div>
}

function Metric({ icon, label, value, note, tone }: { icon: ReactNode; label: string; value: string; note: string; tone: string }) { return <Card className="metric-card"><span className={`metric-icon icon-${tone}`}>{icon}</span><span className="metric-label">{label}</span><strong className="metric-value">{value}</strong><small>{note}</small></Card> }
function CardTitle({ title, note, action }: { title: string; note?: string; action?: ReactNode }) { return <div className="card-title-row"><div><h2>{title}</h2>{note && <p>{note}</p>}</div>{action}</div> }
function titleCase(value: string) { return value[0].toUpperCase() + value.slice(1) }
