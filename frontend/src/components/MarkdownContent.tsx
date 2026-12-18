import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeSanitize from 'rehype-sanitize'
import type { Citation } from '../types'

export function MarkdownContent({ content, trustedSources = [] }: { content: string; trustedSources?: Citation[] }) {
  const trusted = new Set(trustedSources.map((source) => source.url))
  return <div className="markdown-body"><ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeSanitize]} components={{
    a: ({ href, children }) => {
      if (!href || !href.startsWith('https://') || !trusted.has(href)) return <span>{children}</span>
      return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
    },
  }}>{content}</ReactMarkdown></div>
}
