import type { ReactNode } from 'react'

const inlinePattern = /\[([^\]]+)\]\(([^\s)]+)\)|`([^`]+)`|\*\*([^*]+)\*\*|__([^_]+)__|~~([^~]+)~~|(?<!\*)\*([^*]+)\*(?!\*)|(?<!_)_([^_]+)_(?!_)/g

function safeHref(value: string): string | null {
  if (value.startsWith('//')) return null
  try {
    const parsed = new URL(value, 'https://issuetracker.invalid')
    if (['https:', 'http:', 'mailto:'].includes(parsed.protocol)) return value
  } catch {
    return null
  }
  return null
}

function renderInline(text: string, keyPrefix: string): ReactNode[] {
  const nodes: ReactNode[] = []
  let cursor = 0
  let matchIndex = 0

  for (const match of text.matchAll(inlinePattern)) {
    const start = match.index ?? 0
    if (start > cursor) nodes.push(text.slice(cursor, start))

    const key = `${keyPrefix}-${matchIndex++}`
    const [, linkText, href, code, bold, boldUnderscore, strike, italic, italicUnderscore] = match
    if (linkText !== undefined && href !== undefined) {
      const allowedHref = safeHref(href)
      nodes.push(allowedHref
        ? <a key={key} href={allowedHref} rel="noreferrer noopener" target="_blank">{linkText}</a>
        : linkText)
    } else if (code !== undefined) {
      nodes.push(<code key={key}>{code}</code>)
    } else if (bold !== undefined || boldUnderscore !== undefined) {
      nodes.push(<strong key={key}>{bold ?? boldUnderscore}</strong>)
    } else if (strike !== undefined) {
      nodes.push(<del key={key}>{strike}</del>)
    } else {
      nodes.push(<em key={key}>{italic ?? italicUnderscore}</em>)
    }
    cursor = start + match[0].length
  }

  if (cursor < text.length) nodes.push(text.slice(cursor))
  return nodes
}

function isBlockStart(line: string): boolean {
  return /^\s*(```|#{1,6}\s|[-*+]\s|\d+\.\s|>\s?)/.test(line)
}

export function MarkdownContent({ source }: { source: string }) {
  const lines = source.replace(/\r\n?/g, '\n').split('\n')
  const blocks: ReactNode[] = []
  let index = 0

  while (index < lines.length) {
    const line = lines[index]
    if (!line.trim()) {
      index += 1
      continue
    }

    if (line.startsWith('```')) {
      const codeLines: string[] = []
      index += 1
      while (index < lines.length && !lines[index].startsWith('```')) {
        codeLines.push(lines[index])
        index += 1
      }
      if (index < lines.length) index += 1
      blocks.push(<pre key={`block-${index}`}><code>{codeLines.join('\n')}</code></pre>)
      continue
    }

    const heading = /^(#{1,6})\s+(.+)$/.exec(line)
    if (heading) {
      const content = renderInline(heading[2], `heading-${index}`)
      const key = `heading-${index}`
      const level = heading[1].length
      blocks.push(level === 1 ? <h1 key={key}>{content}</h1>
        : level === 2 ? <h2 key={key}>{content}</h2>
          : level === 3 ? <h3 key={key}>{content}</h3>
            : level === 4 ? <h4 key={key}>{content}</h4>
              : level === 5 ? <h5 key={key}>{content}</h5>
                : <h6 key={key}>{content}</h6>)
      index += 1
      continue
    }

    const listMatch = /^\s*([-*+]|\d+\.)\s+(.+)$/.exec(line)
    if (listMatch) {
      const ordered = listMatch[1].endsWith('.')
      const items: ReactNode[] = []
      while (index < lines.length) {
        const item = /^\s*([-*+]|\d+\.)\s+(.+)$/.exec(lines[index])
        if (!item || item[1].endsWith('.') !== ordered) break
        items.push(<li key={`item-${index}`}>{renderInline(item[2], `list-${index}`)}</li>)
        index += 1
      }
      blocks.push(ordered ? <ol key={`list-${index}`}>{items}</ol> : <ul key={`list-${index}`}>{items}</ul>)
      continue
    }

    if (/^>\s?/.test(line)) {
      const quote: string[] = []
      while (index < lines.length && /^>\s?/.test(lines[index])) {
        quote.push(lines[index].replace(/^>\s?/, ''))
        index += 1
      }
      blocks.push(<blockquote key={`quote-${index}`}>{quote.map((text, quoteIndex) => (
        <p key={`quote-line-${quoteIndex}`}>{renderInline(text, `quote-${index}-${quoteIndex}`)}</p>
      ))}</blockquote>)
      continue
    }

    const paragraph = [line]
    index += 1
    while (index < lines.length && lines[index].trim() && !isBlockStart(lines[index])) {
      paragraph.push(lines[index])
      index += 1
    }
    blocks.push(<p key={`paragraph-${index}`}>{paragraph.map((text, paragraphIndex) => (
      <span key={`line-${paragraphIndex}`}>
        {paragraphIndex > 0 && <br />}
        {renderInline(text, `paragraph-${index}-${paragraphIndex}`)}
      </span>
    ))}</p>)
  }

  return <div className="timeline-markdown">{blocks}</div>
}
