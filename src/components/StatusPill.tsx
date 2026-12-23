import React from 'react'
import type { AgentState } from '@/types/protocol'

const STATE_STYLES: Record<AgentState, { dot: string; text: string; bg: string }> = {
  Idle: { dot: 'bg-zinc-500', text: 'text-zinc-300', bg: 'bg-zinc-800/70 border-zinc-700/70' },
  Listening: { dot: 'bg-amber-accent animate-pulse', text: 'text-amber-soft', bg: 'bg-amber-accent/10 border-amber-accent/30' },
  Thinking: { dot: 'bg-amber-accent animate-pulse', text: 'text-amber-soft', bg: 'bg-amber-accent/10 border-amber-accent/30' },
  Planning: { dot: 'bg-amber-accent animate-pulse', text: 'text-amber-soft', bg: 'bg-amber-accent/10 border-amber-accent/30' },
  Executing: { dot: 'bg-amber-soft animate-ping', text: 'text-amber-soft', bg: 'bg-amber-accent/15 border-amber-accent/40' },
  WaitingPermission: { dot: 'bg-orange-400 animate-pulse', text: 'text-orange-300', bg: 'bg-orange-500/10 border-orange-500/30' },
  Completed: { dot: 'bg-emerald-400', text: 'text-emerald-300', bg: 'bg-emerald-500/10 border-emerald-500/30' },
  Failed: { dot: 'bg-red-400', text: 'text-red-300', bg: 'bg-red-500/10 border-red-500/30' },
  Cancelled: { dot: 'bg-amber-400', text: 'text-amber-300', bg: 'bg-amber-500/10 border-amber-500/30' }
}

interface StatusPillProps {
  state: AgentState
}

export function StatusPill({ state }: StatusPillProps): React.JSX.Element {
  const style = STATE_STYLES[state]
  return (
    <span
      role="status"
      aria-live="polite"
      className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium tracking-wide ${style.bg} ${style.text}`}
    >
      <span className={`h-2 w-2 rounded-full ${style.dot}`} />
      {state}
    </span>
  )
}
