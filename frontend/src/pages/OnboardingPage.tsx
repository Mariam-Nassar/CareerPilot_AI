import { useState } from 'react'
import { ArrowLeft, ArrowRight, BarChart3, BrainCircuit, ChartNoAxesCombined, Check, Plus, X } from 'lucide-react'
import { api } from '../services/api'
import type { Career, Experience, Profile } from '../types'
import { Brand, ErrorNotice } from '../components/common'
import { ThemeToggle } from '../components/ThemeToggle'

const options: { id: Career; title: string; description: string; icon: typeof BrainCircuit }[] = [
  { id: 'AI Engineer', title: 'AI Engineer', description: 'Build intelligent applications and machine learning systems.', icon: BrainCircuit },
  { id: 'Data Scientist', title: 'Data Scientist', description: 'Use statistics and modeling to answer complex questions.', icon: ChartNoAxesCombined },
  { id: 'Data Analyst', title: 'Data Analyst', description: 'Find useful patterns and communicate insights with data.', icon: BarChart3 },
]
const levels: { id: Experience; title: string; detail: string }[] = [
  { id: 'beginner', title: 'Beginner', detail: 'I am building my foundations.' },
  { id: 'intermediate', title: 'Intermediate', detail: 'I have some relevant skills or projects.' },
  { id: 'advanced', title: 'Advanced', detail: 'I have substantial experience in this area.' },
]

export function OnboardingPage({ onCancel, onCreated, notify }: {
  onCancel: () => void; onCreated: (profile: Profile) => void; notify: (message: string) => void
}) {
  const [step, setStep] = useState(1)
  const [career, setCareer] = useState<Career>('AI Engineer')
  const [skills, setSkills] = useState<string[]>([])
  const [draft, setDraft] = useState('')
  const [experience, setExperience] = useState<Experience>('beginner')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const addSkill = () => {
    const value = draft.trim().replace(/\s+/g, ' ')
    if (value && !skills.some((skill) => skill.toLowerCase() === value.toLowerCase())) setSkills((current) => [...current, value])
    setDraft('')
  }
  const create = async () => {
    setBusy(true); setError('')
    try {
      const profile = await api.createProfile({ target_career: career, current_skills: skills, experience_level: experience })
      try { await api.generateRoadmap(profile.profile_id) }
      catch (generationError) { notify(`Profile saved. Roadmap generation can be resumed in Skill Analysis. ${String(generationError)}`) }
      onCreated(profile)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Profile could not be created. Please retry.') }
    finally { setBusy(false) }
  }
  return <main className="onboarding-page"><header className="onboarding-top"><button className="button button-quiet" onClick={onCancel}><ArrowLeft size={16} /> Back</button><Brand compact /><span className="step-indicator">Step {step} of 4 <ThemeToggle /></span></header>
    <section className="onboarding-card"><div className="onboarding-progress"><span style={{ width: `${step * 25}%` }} /></div><p className="eyebrow">Your personalized starting point</p>
      {step === 1 && <><h1>Which direction interests you?</h1><p className="page-description">Choose a career to shape your first learning plan. You can update this later.</p><div className="onboard-careers">{options.map(({ id, title, description, icon: Icon }) => <button key={id} className={`onboard-choice ${career === id ? 'choice-selected' : ''}`} onClick={() => setCareer(id)}><span className="choice-icon"><Icon size={22} /></span><span><strong>{title}</strong><small>{description}</small></span>{career === id && <span className="choice-check"><Check size={15} /></span>}</button>)}</div></>}
      {step === 2 && <><h1>What skills do you have today?</h1><p className="page-description">Add tools, concepts, or skills you already know. This helps us tailor the starting point.</p><div className="tag-input"><input value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') { event.preventDefault(); addSkill() } }} placeholder="For example, Python or SQL" aria-label="Add current skill" /><button className="button button-outline" onClick={addSkill}><Plus size={16} /> Add</button></div><div className="skill-tags">{skills.length ? skills.map((skill) => <span className="skill-tag" key={skill}>{skill}<button aria-label={`Remove ${skill}`} onClick={() => setSkills((current) => current.filter((item) => item !== skill))}><X size={14} /></button></span>) : <p className="muted-copy">No current skills added. You can continue with a fresh start.</p>}</div><label className="field-label">You can also paste a list, separated by commas<input className="text-input" onBlur={(event) => { const values = event.target.value.split(/[,;\n]/).map((v) => v.trim()).filter(Boolean); if (values.length) setSkills((current) => [...new Set([...current, ...values])]); event.target.value = '' }} placeholder="Python, Git, Excel" /></label></>}
      {step === 3 && <><h1>Where are you in your journey?</h1><p className="page-description">Your experience level helps set a comfortable pace—not a judgment of your ability.</p><div className="level-options">{levels.map((item) => <button key={item.id} className={`level-choice ${experience === item.id ? 'choice-selected' : ''}`} onClick={() => setExperience(item.id)}><span className="level-radio" /> <span><strong>{item.title}</strong><small>{item.detail}</small></span>{experience === item.id && <Check size={17} className="accent-text" />}</button>)}</div></>}
      {step === 4 && <><h1>Review your starting point</h1><p className="page-description">We’ll save your local profile and create a deterministic starter roadmap. No AI call is needed for this step.</p><div className="review-grid"><Review label="Career path" value={career} /><Review label="Experience" value={levels.find((item) => item.id === experience)?.title ?? experience} /><div className="review-wide"><Review label="Current skills" value={skills.length ? skills.join(', ') : 'None added yet'} /></div></div>{error && <ErrorNotice message={error} />}</>}
      <div className="onboarding-actions">{step > 1 ? <button className="button button-outline" onClick={() => setStep((value) => value - 1)}><ArrowLeft size={16} /> Back</button> : <button className="button button-quiet" onClick={onCancel}>Cancel</button>}{step < 4 ? <button className="button button-primary" onClick={() => setStep((value) => value + 1)}>Continue <ArrowRight size={16} /></button> : <button className="button button-primary" onClick={create} disabled={busy}>{busy ? 'Saving profile and roadmap…' : 'Create my learning plan'} <ArrowRight size={16} /></button>}</div>
    </section><p className="onboarding-footnote">Local profile selection is not authentication. Avoid entering personal identifiers.</p>
  </main>
}

function Review({ label, value }: { label: string; value: string }) { return <div className="review-item"><small>{label}</small><strong>{value}</strong></div> }
