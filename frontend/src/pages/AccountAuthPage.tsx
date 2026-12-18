import { useState, type FormEvent } from 'react'
import { ArrowRight, Eye, EyeOff, LockKeyhole, UserRound } from 'lucide-react'
import { Brand, ErrorNotice } from '../components/common'
import { ThemeToggle } from '../components/ThemeToggle'

export type AuthMode = 'login' | 'signup'

export function AccountAuthPage({ mode, onMode, onSubmit, busy, error }: {
  mode: AuthMode; onMode: (mode: AuthMode) => void
  onSubmit: (values: { full_name?: string; email: string; password: string }) => void
  busy: boolean; error: string
}) {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [visible, setVisible] = useState(false)
  const [localError, setLocalError] = useState('')
  const signup = mode === 'signup'
  const submit = (event: FormEvent) => {
    event.preventDefault(); setLocalError('')
    if (signup && password !== confirm) { setLocalError('Passwords do not match.'); return }
    onSubmit({ full_name: name, email, password })
  }
  return <main className="login-page"><header><Brand /><ThemeToggle /></header><section className="login-card account-auth-card">
    <span className="login-icon">{signup ? <UserRound size={21} /> : <LockKeyhole size={21} />}</span>
    <p className="eyebrow">Your learning journey</p><h1>{signup ? 'Create your account' : 'Welcome back'}</h1>
    <p>{signup ? 'Save your roadmap and learning progress in a private account.' : 'Log in to continue your saved career roadmap.'}</p>
    {(error || localError) && <ErrorNotice message={localError || error} />}
    <form onSubmit={submit}>
      {signup && <><label htmlFor="account-name">Full name</label><input id="account-name" autoComplete="name" maxLength={100} required value={name} onChange={(event) => setName(event.target.value)} /></>}
      <label htmlFor="account-email">Email address</label><input id="account-email" type="email" autoComplete="email" maxLength={254} required value={email} onChange={(event) => setEmail(event.target.value)} />
      <label htmlFor="account-password">Password</label><div className="password-input-wrap"><input id="account-password" type={visible ? 'text' : 'password'} autoComplete={signup ? 'new-password' : 'current-password'} minLength={signup ? 12 : 1} maxLength={128} required value={password} onChange={(event) => setPassword(event.target.value)} /><button type="button" className="password-visibility" aria-label={visible ? 'Hide password' : 'Show password'} onClick={() => setVisible((value) => !value)}>{visible ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>
      {signup && <><label htmlFor="account-confirm">Confirm password</label><input id="account-confirm" type={visible ? 'text' : 'password'} autoComplete="new-password" minLength={12} maxLength={128} required value={confirm} onChange={(event) => setConfirm(event.target.value)} /><small>Use at least 12 characters.</small></>}
      <button className="button button-primary" type="submit" disabled={busy}>{busy ? 'Please wait…' : signup ? 'Create account' : 'Log in'} <ArrowRight size={16} /></button>
    </form>
    <p className="auth-switch">{signup ? 'Already have an account?' : 'New to Pathfinders?'} <button type="button" onClick={() => { setLocalError(''); onMode(signup ? 'login' : 'signup') }}>{signup ? 'Log in' : 'Sign up'}</button></p>
  </section></main>
}
