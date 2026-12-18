import { useState, type ReactNode } from 'react'
import { Activity, BarChart3, BookOpen, Bot, ChevronDown, Compass, LayoutDashboard, LogOut, Map, Menu, Settings, X } from 'lucide-react'
import type { Account, PageKey, Profile } from '../types'
import { Brand } from './common'
import { ThemeToggle } from './ThemeToggle'

const groups: { title: string; items: { key: PageKey; label: string; icon: typeof Compass }[] }[] = [
  { title: 'Workspace', items: [
    { key: 'overview', label: 'Overview', icon: LayoutDashboard }, { key: 'analysis', label: 'Skill Analysis', icon: BarChart3 },
    { key: 'roadmap', label: 'My Roadmap', icon: Map }, { key: 'resources', label: 'Learning Resources', icon: BookOpen },
  ] },
  { title: 'AI Assistant', items: [{ key: 'advisor', label: 'AI Career Advisor', icon: Bot }] },
  { title: 'Tracking', items: [{ key: 'progress', label: 'My Progress', icon: Activity }, { key: 'workflows', label: 'Workflow Monitor', icon: Activity }] },
  { title: 'Account', items: [{ key: 'settings', label: 'Settings', icon: Settings }] },
]

export function AppShell({ children, active, onNavigate, profiles, profile, account, onAccountSettings, onProfileChange, onLogout }: {
  children: ReactNode; active: PageKey; onNavigate: (page: PageKey) => void
  profiles: Profile[]; profile: Profile; onProfileChange: (id: string) => void
  account?: Account | null; onAccountSettings?: () => void
  onLogout?: () => void
}) {
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [accountOpen, setAccountOpen] = useState(false)
  const nav = <nav className="nav-groups" aria-label="Main navigation">{groups.map((group) => <div className="nav-group" key={group.title}>
    <p className="nav-label">{group.title}</p>{group.items.map(({ key, label, icon: Icon }) => <button key={key} className={`nav-item ${active === key ? 'nav-active' : ''}`} onClick={() => { onNavigate(key); setDrawerOpen(false) }}>
      <Icon size={18} strokeWidth={1.8} /><span>{label}</span>{key === 'advisor' && <span className="nav-dot" />}
    </button>)}</div>)}</nav>
  return <div className="app-shell">
    {drawerOpen && <button className="drawer-backdrop" aria-label="Close navigation" onClick={() => setDrawerOpen(false)} />}
    <aside className={`sidebar ${drawerOpen ? 'sidebar-open' : ''}`}>
      <div className="sidebar-brand"><Brand compact /><button className="icon-button mobile-close" aria-label="Close navigation" onClick={() => setDrawerOpen(false)}><X size={20} /></button></div>
      <div className="profile-mini"><span className="avatar">{profile.target_career.slice(0, 1)}</span><div><strong>{profile.target_career}</strong><small>{profile.experience_level[0].toUpperCase() + profile.experience_level.slice(1)} level</small></div></div>
      {nav}
      <div className="sidebar-foot"><span className="local-indicator" /> {account ? 'Saved to your account' : 'Local profile'}</div>
    </aside>
    <main className="main-column"><header className="topbar">
      <button className="icon-button mobile-menu" aria-label="Open navigation" onClick={() => setDrawerOpen(true)}><Menu size={20} /></button>
      <div className="breadcrumbs"><Compass size={16} /><span>Pathfinders</span><span className="crumb-sep">/</span><strong>{groups.flatMap((group) => group.items).find((item) => item.key === active)?.label}</strong></div>
      <div className="topbar-tools"><label className="profile-select-label"><span>Active profile</span><span className="profile-select"><select value={profile.profile_id} onChange={(event) => onProfileChange(event.target.value)} aria-label="Switch local profile">{profiles.map((item) => <option key={item.profile_id} value={item.profile_id}>{item.target_career} · {item.experience_level}</option>)}</select><ChevronDown size={15} /></span></label><ThemeToggle />{account && onLogout && <div className="account-menu-wrap"><button className="account-trigger" aria-label={`Account menu for ${account.full_name}`} aria-expanded={accountOpen} onClick={() => setAccountOpen((open) => !open)}><span className="avatar account-avatar">{account.full_name.trim().slice(0, 1).toUpperCase()}</span><span className="account-trigger-name">{account.full_name.split(/\s+/)[0]}</span><ChevronDown size={15} /></button>{accountOpen && <div className="dropdown-menu account-dropdown"><strong>{account.full_name}</strong><small>{account.email}</small><button onClick={() => { setAccountOpen(false); onAccountSettings?.() }}><Settings size={16} /> Settings</button><button onClick={() => { setAccountOpen(false); onLogout() }}><LogOut size={16} /> Log Out</button></div>}</div>}{!account && onLogout && <button className="icon-button logout-button" onClick={onLogout} aria-label="Log out" title="Log out"><LogOut size={16} /></button>}</div>
    </header><div className="content-wrap">{children}</div></main>
  </div>
}
