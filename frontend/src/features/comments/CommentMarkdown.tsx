import ReactMarkdown from 'react-markdown'

type CommentMarkdownProps = {
  content: string
}

export function CommentMarkdown({ content }: CommentMarkdownProps) {
  return (
    <div className="comment-markdown">
      <ReactMarkdown>{content}</ReactMarkdown>
    </div>
  )
}
