import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { MarkdownContent } from './MarkdownContent'
import { ProgressBar } from './common'

afterEach(cleanup)

describe('current-execution citations', () => {
  it('links only sources verified for the current response', () => {
    render(<MarkdownContent content={'[Verified source](https://example.org/guide)\n\n[Unverified source](https://example.org/old)'} trustedSources={[{ title: 'Guide', source_name: 'Example', url: 'https://example.org/guide' }]} />)

    expect(screen.getByRole('link', { name: 'Verified source' }).getAttribute('href')).toBe('https://example.org/guide')
    expect(screen.queryByRole('link', { name: 'Unverified source' })).toBeNull()
  })
})

describe('progress display', () => {
  it('clamps displayed values to the accessible 0–100 range', () => {
    const { rerender } = render(<ProgressBar value={125} label="Roadmap progress" />)
    expect(screen.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('100')
    rerender(<ProgressBar value={-5} label="Roadmap progress" />)
    expect(screen.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('0')
  })
})
