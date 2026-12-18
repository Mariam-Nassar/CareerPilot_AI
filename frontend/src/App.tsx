import { useEffect, useState } from 'react'
import { Activity } from 'lucide-react'
import { AppShell } from './components/AppShell'
import { ErrorNotice } from './components/common'
import { ThemeToggle } from './components/ThemeToggle'
import { api } from './services/api'
import type { Account, PageKey, Profile } from './types'
import { AdvisorPage } from './pages/AdvisorPage'
import { AccountAuthPage, type AuthMode } from './pages/AccountAuthPage'
import { LandingPage } from './pages/LandingPage'
import { OnboardingPage } from './pages/OnboardingPage'
import { OverviewPage } from './pages/OverviewPage'
import { ProgressPage } from './pages/ProgressPage'
import { ResourcesPage } from './pages/ResourcesPage'
import { RoadmapPage } from './pages/RoadmapPage'
import { SettingsPage } from './pages/SettingsPage'
import { SkillAnalysisPage } from './pages/SkillAnalysisPage'
import { WorkflowPage } from './pages/WorkflowPage'

const profileStorageKey = 'pathfinders.activeProfile'

function storedProfileId() {
  try { return localStorage.getItem(profileStorageKey) ?? '' } catch { return '' }
}

function applyProfiles(items: Profile[], setProfiles: (items: Profile[]) => void,
                       setActiveId: (id: string) => void) {
  setProfiles(items)
  const storedId = storedProfileId()
  if (storedId && !items.some((item) => item.profile_id === storedId)) {
    try { localStorage.removeItem(profileStorageKey) } catch { /* The workspace can still continue without saved selection. */ }
    setActiveId('')
  } else setActiveId(storedId)
}

export default function App() {
  const [profiles, setProfiles] = useState<Profile[]>([])
  const [activeId, setActiveId] = useState(storedProfileId)
  const [page, setPage] = useState<PageKey>('overview')
  const [onboarding, setOnboarding] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')
  const [authRequired, setAuthRequired] = useState(false)
  const [authenticated, setAuthenticated] = useState(true)
  const [authBusy, setAuthBusy] = useState(false)
  const [authError, setAuthError] = useState('')
  const [authPage, setAuthPage] = useState<'landing' | AuthMode>('landing')
  const [account, setAccount] = useState<Account | null>(null)
  const notify = (message: string) => { setToast(message); window.setTimeout(() => setToast(''), 4200) }

  useEffect(() => {
    const controller = new AbortController()
    let mounted = true
    api.authStatus(controller.signal).then((auth) => {
      if (!mounted) return
      setAuthRequired(auth.required)
      setAuthenticated(auth.authenticated)
      setAccount(auth.account)
      if (!auth.authenticated) { setLoading(false); return }
      return api.profiles(controller.signal).then((items) => {
        if (mounted) { applyProfiles(items, setProfiles, setActiveId); if (auth.required && items.length && !storedProfileId()) setActiveId(items[0].profile_id); setError('') }
      })
    }).catch((cause) => {
      if (mounted && !controller.signal.aborted) setError(cause instanceof Error ? cause.message : 'The local API could not be reached.')
    }).finally(() => { if (mounted) setLoading(false) })
    return () => { mounted = false; controller.abort() }
  }, [])

  useEffect(() => {
    try {
      if (activeId) localStorage.setItem(profileStorageKey, activeId)
      else localStorage.removeItem(profileStorageKey)
    } catch { /* Profile selection still works for the current visit. */ }
  }, [activeId])

  const refreshProfiles = async () => {
    setLoading(true)
    setError('')
    try { applyProfiles(await api.profiles(), setProfiles, setActiveId) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Profiles could not be refreshed.') }
    finally { setLoading(false) }
  }
  const authenticate = async (values: { full_name?: string; email: string; password: string }, mode: AuthMode) => {
    setAuthBusy(true); setAuthError('')
    try {
      const result = mode === 'signup' ? await api.register(values) : await api.login(values)
      setAccount(result.account)
      setAuthenticated(true)
      const items = await api.profiles()
      applyProfiles(items, setProfiles, setActiveId)
      if (items.length) chooseProfile(items[0].profile_id)
      else { setActiveId(''); setOnboarding(true) }
      setAuthPage('landing')
    } catch (cause) { setAuthenticated(false); setAuthError(cause instanceof Error ? cause.message : 'Sign in could not be completed.') }
    finally { setAuthBusy(false) }
  }
  const logout = async () => {
    try { await api.logout() } catch { /* The UI clears its session if the service is unavailable. */ }
    setAuthenticated(false); setAccount(null); setProfiles([]); setActiveId(''); setOnboarding(false); setPage('overview'); setAuthPage('landing')
  }
  const profile = profiles.find((item) => item.profile_id === activeId)
  const chooseProfile = (id: string) => { setActiveId(id); setPage('overview'); setOnboarding(false) }
  const createDone = (created: Profile) => { setProfiles((items) => [...items, created]); chooseProfile(created.profile_id); notify('Your profile and starter roadmap are ready.') }
  const pageContent = () => {
    if (!profile) return null
    switch (page) {
      case 'overview': return <OverviewPage profile={profile} onNavigate={setPage} />
      case 'analysis': return <SkillAnalysisPage profile={profile} onRoadmap={() => setPage('roadmap')} />
      case 'roadmap': return <RoadmapPage profile={profile} />
      case 'resources': return <ResourcesPage profile={profile} />
      case 'advisor': return <AdvisorPage key={profile.profile_id} profile={profile} />
      case 'progress': return <ProgressPage profile={profile} />
      case 'workflows': return <WorkflowPage profile={profile} notify={notify} />
      case 'settings': return <SettingsPage key={profile.profile_id} profile={profile} profiles={profiles} account={account} onAccountUpdate={setAccount} onProfileChange={chooseProfile} onDeleted={() => { setActiveId(''); setProfiles((items) => items.filter((item) => item.profile_id !== profile.profile_id)); setPage('overview') }} notify={notify} />
    }
  }

  if (authRequired && !authenticated) {
    if (authPage === 'landing') return <LandingPage profiles={[]} onStart={() => { setAuthPage('signup'); setAuthError('') }} onContinue={() => undefined} onLogin={() => { setAuthPage('login'); setAuthError('') }} onSignup={() => { setAuthPage('signup'); setAuthError('') }} />
    return <AccountAuthPage mode={authPage} onMode={(mode) => { setAuthPage(mode); setAuthError('') }} onSubmit={(values) => { void authenticate(values, authPage) }} busy={authBusy} error={authError} />
  }
  if (loading && profiles.length === 0 && !onboarding) return <div className="app-loading"><img src="/favicon.svg" alt="" /><span>Preparing your Pathfinders workspace…</span></div>
  if (error && profiles.length === 0) return <div className="app-error"><div className="error-heading"><img src="/favicon.svg" alt="" /><ThemeToggle /></div><h1>Pathfinders could not connect</h1><ErrorNotice message={error} onRetry={() => { void refreshProfiles() }} /><p>Start the local FastAPI service, then refresh this page.</p><code>python -m uvicorn api.main:app --host 127.0.0.1 --port 8000</code></div>
  if (onboarding) return <><OnboardingPage onCancel={() => setOnboarding(false)} onCreated={createDone} notify={notify} />{toast && <div className="toast" role="status">{toast}</div>}</>
  if (!profile) return <><LandingPage profiles={profiles} onStart={() => setOnboarding(true)} onContinue={chooseProfile} />{toast && <div className="toast" role="status">{toast}</div>}</>
  return <><AppShell active={page} onNavigate={setPage} profiles={profiles} profile={profile} account={account} onAccountSettings={() => setPage('settings')} onProfileChange={chooseProfile} onLogout={authRequired ? () => { void logout() } : undefined}>{pageContent()}</AppShell>{toast && <div className="toast" role="status"><Activity size={16} />{toast}<button aria-label="Dismiss notification" onClick={() => setToast('')}>×</button></div>}</>
}
