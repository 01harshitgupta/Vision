import React from 'react'
import { OctagonX } from 'lucide-react'

interface EmergencyStopButtonProps {
  active: boolean
  disabled?: boolean
  onStop: () => void
}

export function EmergencyStopButton({
  active,
  disabled = false,
  onStop
}: EmergencyStopButtonProps): React.JSX.Element {
  return (
    <button
      type="button"
      onClick={onStop}
      disabled={disabled || !active}
      aria-label="Emergency stop current task"
      className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-semibold uppercase tracking-wider transition-colors focus:outline-none focus:ring-2 focus:ring-red-400/60 ${
        active && !disabled
          ? 'border-red-500/60 bg-red-600/20 text-red-200 hover:bg-red-600/35'
          : 'cursor-not-allowed border-red-900/40 bg-red-950/20 text-red-400/40'
      }`}
    >
      <OctagonX className="h-3.5 w-3.5" />
      Stop
    </button>
  )
}
