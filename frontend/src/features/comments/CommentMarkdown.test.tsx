import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { CommentMarkdown } from './CommentMarkdown'

describe('CommentMarkdown', () => {
  it('renders Markdown formatting', () => {
    render(<CommentMarkdown content="**Important** and *emphasized*" />)

    expect(screen.getByText('Important').tagName).toBe('STRONG')
    expect(screen.getByText('emphasized').tagName).toBe('EM')
  })

  it('does not render raw HTML', () => {
    render(
      <CommentMarkdown content={'<img src=x onerror="alert(1)" />'} />,
    )

    expect(screen.queryByRole('img')).not.toBeInTheDocument()
    expect(screen.getByText(/<img/)).toBeInTheDocument()
  })

  it('renders Markdown links', () => {
    render(<CommentMarkdown content="[OpenAI](https://openai.com)" />)

    expect(screen.getByRole('link', { name: 'OpenAI' })).toHaveAttribute(
      'href',
      'https://openai.com',
    )
  })
})
