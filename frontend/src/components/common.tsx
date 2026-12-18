import type { ReactNode } from 'react'
import { ArrowUpRight, Compass, LoaderCircle, Sparkles } from 'lucide-react'
import { useTheme } from '../theme/themeContext'

export function Brand({ compact = false }: { compact?: boolean }) {
  const { theme } = useTheme()
  return <div className={`brand-lockup ${compact ? 'brand-compact' : ''}`}>
    <img src={theme === 'dark' ? '/pathfinders_logo_dark.svg' : '/pathfinders_logo.svg'} alt="Pathfinders — Find your path. Build your future." />
  </div>
}

export function PageHeading({ eyebrow, title, description, action }: {
  eyebrow: string; title: string; description?: string; action?: ReactNode
}) {
  return <header className="page-heading"><div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1>{description && <p className="page-description">{description}</p>}</div>{action}</header>
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <section className={`card ${className}`}>{children}</section>
}

export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: string }) {
  return <span className={`badge badge-${tone}`}>{children}</span>
}

export function EmptyState({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return <div className="empty-state"><span className="empty-icon"><Compass size={23} /></span><h3>{title}</h3><p>{description}</p>{action}</div>
}

export function Busy({ label = 'Loading your workspace…' }: { label?: string }) {
  return <div className="busy"><LoaderCircle className="spin" size={20} />{label}</div>
}

export function ErrorNotice({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div className="notice notice-error" role="alert"><span>{message}</span>{onRetry && <button className="button button-small" onClick={onRetry}>Try again</button>}</div>
}

export function PrimaryButton({ children, onClick, disabled, type = 'button' }: {
  children: ReactNode; onClick?: () => void; disabled?: boolean; type?: 'button' | 'submit'
}) {
  return <button className="button button-primary" type={type} onClick={onClick} disabled={disabled}>{children}<ArrowUpRight size={16} /></button>
}

export function LoadingAction({ children }: { children: ReactNode }) {
  return <span className="inline-flex items-center gap-2"><Sparkles size={15} />{children}</span>
}

export function ProgressBar({ value, label, tone = 'primary' }: { value: number; label?: string; tone?: string }) {
  const safeValue = Math.min(100, Math.max(0, value))
  return <div className="progress-wrap">{label && <div className="progress-label"><span>{label}</span><strong>{safeValue.toFixed(0)}%</strong></div>}<div className="progress-track" role="progressbar" aria-valuenow={safeValue} aria-valuemin={0} aria-valuemax={100}><span className={`progress-fill fill-${tone}`} style={{ width: `${safeValue}%` }} /></div></div>
}
