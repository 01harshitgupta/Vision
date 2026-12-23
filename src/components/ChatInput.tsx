import React, { useState, type FormEvent } from 'react'
import { Send } from 'lucide-react'

interface ChatInputProps {
  disabled?: boolean
  placeholder?: string
  onSubmit: (instruction: string) => void
}

export function ChatInput({
  disabled = false,
  placeholder = 'Give JARVIS a command (e.g. "open notepad")...',
  onSubmit
}: ChatInputProps): React.JSX.Element {
  const [value, setValue] = useState('')

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    const trimmed = value.trim()
    if (!trimmed || disabled) return
    onSubmit(trimmed)
    setValue('')
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-1 items-center gap-2">
      <input
        type="text"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        disabled={disabled}
        placeholder={placeholder}
        aria-label="Command input"
        className="w-full rounded-md border border-border bg-obsidian px-3.5 py-2.5 text-sm text-zinc-100 placeholder-zinc-500 transition-colors focus:border-amber-accent/60 focus:outline-none focus:ring-1 focus:ring-amber-accent/40 disabled:cursor-not-allowed disabled:opacity-60"
      />
      <button
        type="submit"
        disabled={disabled || value.trim().length === 0}
        aria-label="Send command"
        className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-md border border-amber-accent/50 bg-amber-accent/15 px-4 text-sm font-medium text-amber-soft transition-colors hover:bg-amber-accent/25 focus:outline-none focus:ring-2 focus:ring-amber-accent/50 disabled:cursor-not-allowed disabled:border-border disabled:bg-surface disabled:text-zinc-600"
      >
        <Send className="h-4 w-4" />
        Send
      </button>
    </form>
  )
}
