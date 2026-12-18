import { useCallback, useEffect, useState } from 'react'
import { ArrowRight, Check, CircleHelp, Sparkles, Target } from 'lucide-react'
import { api } from '../services/api'
import type { Analysis, Profile } from '../types'
import { Badge, Busy, Card, ErrorNotice, PageHeading, ProgressBar } from '../components/common'
import { MarkdownContent } from '../components/MarkdownContent'

export function SkillAnalysisPage({ profile, onRoadmap }: { profile: Profile; onRoadmap: () => void }) {
  const [data, setData] = useState<Analysis | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [explanation, setExplanation] = useState('')
  const [explaining, setExplaining] = useState(false)
  const load = useCallback((signal?: AbortSignal) => api.analysis(profile.profile_id, signal).then(setData).catch((cause) => { if (!signal?.aborted) setError(cause.message) }), [profile.profile_id])
  useEffect(() => { const controller = new AbortController(); void load(controller.signal); return () => controller.abort() }, [load])
  const build = async () => { setLoading(true); setError(''); setSuccess(''); try { const roadmap = await api.generateRoadmap(profile.profile_id); setSuccess(`Your roadmap is saved with ${roadmap.steps.length} learning steps.`); onRoadmap() } catch (cause) { setError(cause instanceof Error ? cause.message : 'Roadmap could not be created.') } finally { setLoading(false) } }
  const explain = async () => { setExplaining(true); setError(''); try { const workflows = await api.workflows(profile.profile_id); const latest = workflows.find((item) => item.workflow_type === 'career_analysis' && item.run_status === 'completed'); if (!latest) throw new Error('Generate a roadmap before requesting its optional AI explanation.'); const result = await api.explainAnalysis(profile.profile_id, latest.workflow_id); setExplanation(result.answer) } catch (cause) { setError(cause instanceof Error ? cause.message : 'The explanation could not be completed.') } finally { setExplaining(false) } }
  if (error && !data) return <ErrorNotice message={error} onRetry={() => { setError(''); void load() }} />
  if (!data) return <Busy />
  const { analysis, coverage, career } = data
  return <div className="page-stack"><PageHeading eyebrow="Career fit" title="Skill analysis" description={`A transparent comparison for the ${career.title} starter profile.`} action={<Badge tone="primary"><Target size={13} /> Curated starter list</Badge>} />
    <Card className="analysis-summary"><div><p className="eyebrow">Your current picture</p><h2>{career.title}</h2><p>{career.description}</p></div><div className="coverage-number"><strong>{coverage.match_percentage.toFixed(1)}%</strong><small>skill coverage</small></div></Card>
    <ProgressBar value={coverage.match_percentage} label="Matched against curated required skills" tone="primary" />
    <div className="skill-columns"><SkillGroup title="Skills you already list" tone="success" items={analysis.matched_skills} note="These matched the curated list." /><SkillGroup title="Skills to explore" tone="warning" items={analysis.missing_skills} note="These are gaps in this learning starter list." /></div>
    <Card><div className="card-title-row"><div><h2>Additional skills</h2><p>Skills in your profile outside this career’s starter list.</p></div><Badge>{analysis.additional_skills.length} extra</Badge></div><div className="skill-tags">{analysis.additional_skills.length ? analysis.additional_skills.map((skill) => <Badge key={skill} tone="neutral">{skill}</Badge>) : <span className="muted-copy">No additional skills recorded.</span>}</div><div className="requirements-row"><CircleHelp size={16} /><span>Curated requirement set · {analysis.total_required_skills} skills</span><details><summary>View requirements</summary><p>{career.description}</p><div className="skill-tags">{career.required_skills.map((skill) => <Badge key={skill}>{skill}</Badge>)}</div></details></div></Card>
    {error && <ErrorNotice message={error} onRetry={build} />}{success && <div className="notice notice-success">{success}</div>}{explanation && <Card><div className="card-title-row"><div><h2>AI explanation</h2><p>Gemini explanation of your saved analysis.</p></div><Badge tone="primary">Optional AI guidance</Badge></div><div className="explanation-content"><MarkdownContent content={explanation} /></div></Card>}
    <div className="page-action-row"><p>Coverage is a learning guide, not a measure of competence or employability.</p><div className="analysis-actions"><button className="button button-outline" onClick={explain} disabled={explaining}>{explaining ? 'Asking Gemini…' : 'Explain with AI'} <Sparkles size={15} /></button><button className="button button-primary" onClick={build} disabled={loading}>{loading ? 'Creating roadmap…' : 'Generate or refresh roadmap'} {loading ? <Sparkles size={16} /> : <ArrowRight size={16} />}</button></div></div>
  </div>
}

function SkillGroup({ title, tone, items, note }: { title: string; tone: string; items: string[]; note: string }) { return <Card><div className="card-title-row"><h2>{title}</h2><Badge tone={tone}>{items.length}</Badge></div><p className="muted-copy">{note}</p><div className="skill-list">{items.length ? items.map((skill) => <div className={`skill-item skill-${tone}`} key={skill}><span>{tone === 'success' ? <Check size={15} /> : <Sparkles size={15} />}</span><strong>{skill}</strong></div>) : <span className="muted-copy">Nothing to show here yet.</span>}</div></Card> }
