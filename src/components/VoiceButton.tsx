import React from 'react'
import { Loader2, Mic, Square } from 'lucide-react'

interface VoiceButtonProps {
  listening: boolean
  transcribing?: boolean
  disabled?: boolean
  onToggle: () => void
}

export function VoiceButton({
  listening,
  transcribing = false,
  disabled = false,
  onToggle
}: VoiceButtonProps): React.JSX.Element {
  const label = transcribing
    ? 'Transcribing audio'
    : listening
      ? 'Stop recording'
      : 'Start voice command'

  return (
    <button
      type="button"
      onClick={onToggle}
      disabled={disabled || transcribing}
      aria-label={label}
      aria-pressed={listening}
      title={label}
      className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-md border transition-colors focus:outline-none focus:ring-2 focus:ring-amber-accent/50 disabled:cursor-not-allowed disabled:opacity-50 ${
        listening
          ? 'animate-pulse border-amber-accent bg-amber-accent/25 text-amber-soft'
          : 'border-border bg-obsidian text-zinc-300 hover:border-amber-accent/50 hover:text-amber-soft'
      }`}
    >
      {transcribing ? (
        <Loader2 className="h-4 w-4 animate-spin text-amber-soft" />
      ) : listening ? (
        <Square className="h-3.5 w-3.5 fill-current" />
      ) : (
        <Mic className="h-4 w-4" />
      )}
    </button>
  )
}
