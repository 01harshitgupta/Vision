import React from 'react'
import { AlertCircle, Bot, User } from 'lucide-react'
import type { ChatEntry } from '@/types/protocol'

interface ChatMessageProps {
  entry: ChatEntry
}

export function ChatMessage({ entry }: ChatMessageProps): React.JSX.Element {
  const isUser = entry.role === 'user'
  const isError = entry.role === 'error'

  return (
    <div className={`flex gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}>
      {!isUser && (
        <div
          className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md border ${
            isError
              ? 'border-red-500/30 bg-red-500/10 text-red-300'
              : 'border-amber-accent/30 bg-amber-accent/10 text-amber-soft'
          }`}
        >
          {isError ? <AlertCircle className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
        </div>
      )}

      <div
        className={`max-w-[78%] rounded-lg border px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap ${
          isUser
            ? 'border-amber-accent/25 bg-amber-accent/10 text-zinc-100'
            : isError
              ? 'border-red-500/30 bg-red-950/30 text-red-200'
              : 'border-border bg-charcoal text-zinc-200'
        }`}
      >
        {entry.content}
      </div>

      {isUser && (
        <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-border bg-surface text-zinc-300">
          <User className="h-4 w-4" />
        </div>
      )}
    </div>
  )
}
