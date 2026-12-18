import { Moon, Sun } from 'lucide-react'
import { useTheme } from '../theme/themeContext'

export function ThemeToggle() {
  const { theme, toggleTheme } = useTheme()
  const next = theme === 'light' ? 'dark' : 'light'
  return <button className="icon-button theme-toggle" type="button" aria-label={`Switch to ${next} mode`} aria-pressed={theme === 'dark'} onClick={toggleTheme}>
    {theme === 'light' ? <Moon size={17} aria-hidden="true" /> : <Sun size={17} aria-hidden="true" />}
  </button>
}
