import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { MarkdownContent } from './MarkdownContent'

describe('MarkdownContent', () => {
  it('renders common Markdown while treating HTML as text', () => {
    const source = '<img src=x onerror=alert(1)> **safe** and [unsafe](javascript:alert(1))'
    const { container } = render(<MarkdownContent source={source} />)

    expect(screen.getByText('safe', { selector: 'strong' })).toBeInTheDocument()
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('a')).toBeNull()
    expect(container.textContent).toContain('<img src=x onerror=alert(1)>')
  })

  it('renders safe links and code blocks', () => {
    const { container } = render(
      <MarkdownContent source={'[Docs](https://example.com)\n\n```ts\nconst value = 1\n```'} />,
    )

    expect(screen.getByRole('link', { name: 'Docs' })).toHaveAttribute('href', 'https://example.com')
    expect(screen.getByText('const value = 1')).toBeInTheDocument()
    expect(container.querySelector('pre code')).toBeInTheDocument()
  })
})
