import { isValidElement, useEffect, useId, useState, type ClipboardEvent, type ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Check, Copy } from 'lucide-react'
import './markdown-style.css'

function selectionMarkdown(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent || ''
  if (!(node instanceof Element)) return Array.from(node.childNodes).map(selectionMarkdown).join('')
  const text = Array.from(node.childNodes).map(selectionMarkdown).join('')
  switch (node.tagName.toLowerCase()) {
    case 'strong': case 'b': return `**${text}**`
    case 'em': case 'i': return `*${text}*`
    case 'code': return `\`${text}\``
    case 'pre': return `\n\n\`\`\`\n${node.textContent || ''}\n\`\`\`\n\n`
    case 'a': return `[${text}](${node.getAttribute('href') || ''})`
    case 'li': return `- ${text.trim()}\n`
    case 'ul': case 'ol': return `\n${text}\n`
    case 'p': return `${text}\n\n`
    case 'br': return '\n'
    case 'h1': case 'h2': case 'h3': case 'h4': case 'h5': case 'h6': return `${'#'.repeat(Number(node.tagName[1]))} ${text}\n\n`
    default: return text
  }
}

function MermaidDiagram({ source }: { source: string }) {
  const id = `diagram-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`
  const [svg, setSvg] = useState('')
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let cancelled = false
    setSvg(''); setFailed(false)
    import('mermaid').then(async ({ default: mermaid }) => {
      mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', theme: 'neutral' })
      const result = await mermaid.render(id, source)
      if (!cancelled) setSvg(result.svg)
    }).catch(() => { if (!cancelled) setFailed(true) })
    return () => { cancelled = true }
  }, [id, source])
  if (failed) return <pre className="diagram-fallback"><code>{source}</code></pre>
  if (!svg) return <div className="diagram-loading">正在绘制流程图…</div>
  return <div className="mermaid-diagram" dangerouslySetInnerHTML={{ __html: svg }}/>
}

function MarkdownBlock({ source }: { source: string }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(source)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch { setCopied(false) }
  }
  return <div className="markdown-block">
    <div className="markdown-block-header"><span>markdown</span><button onClick={copy} title="复制 Markdown" aria-label="复制 Markdown">{copied ? <Check size={15}/> : <Copy size={15}/>}</button></div>
    <pre><code>{source}</code></pre>
  </div>
}

export default function MarkdownMessage({ content }: { content: string }) {
  function copySelection(event: ClipboardEvent<HTMLDivElement>) {
    const selection = window.getSelection()
    if (!selection || selection.isCollapsed || !selection.rangeCount || !event.currentTarget.contains(selection.anchorNode)) return
    const range = selection.getRangeAt(0)
    const fragment = range.cloneContents()
    let markdown = selectionMarkdown(fragment).trim()
    let parent = range.commonAncestorContainer instanceof Element ? range.commonAncestorContainer : range.commonAncestorContainer.parentElement
    while (parent && parent !== event.currentTarget) {
      const tag = parent.tagName.toLowerCase()
      if (tag === 'strong' || tag === 'b') markdown = `**${markdown}**`
      if (tag === 'em' || tag === 'i') markdown = `*${markdown}*`
      if (tag === 'code' && parent.parentElement?.tagName.toLowerCase() !== 'pre') markdown = `\`${markdown}\``
      parent = parent.parentElement
    }
    if (!markdown) return
    event.preventDefault()
    event.clipboardData.setData('text/plain', markdown)
  }
  return <div className="markdown-message" onCopy={copySelection}>
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={{
      pre({ children }) {
        if (isValidElement<{ className?: string; children?: ReactNode }>(children)) {
          const language = children.props.className || ''
          const source = String(children.props.children).replace(/\n$/, '')
          if (language.includes('language-mermaid')) return <MermaidDiagram source={source}/>
          if (/language-(markdown|md)\b/.test(language)) return <MarkdownBlock source={source}/>
        }
        return <pre>{children}</pre>
      },
    }}>{content}</ReactMarkdown>
  </div>
}
