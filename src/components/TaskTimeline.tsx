import React, { useState } from 'react'
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Loader2,
  MinusCircle,
  XCircle
} from 'lucide-react'
import type { StepStatus, TimelineStep } from '@/types/protocol'

function StepIcon({ status }: { status: StepStatus }): React.JSX.Element {
  switch (status) {
    case 'running':
      return <Loader2 className="h-4 w-4 animate-spin text-amber-soft" />
    case 'success':
      return <CheckCircle2 className="h-4 w-4 text-emerald-400" />
    case 'failed':
      return <XCircle className="h-4 w-4 text-red-400" />
    case 'skipped':
      return <MinusCircle className="h-4 w-4 text-zinc-500" />
    default:
      return <Clock className="h-4 w-4 text-zinc-500" />
  }
}

function StepCard({ step }: { step: TimelineStep }): React.JSX.Element {
  const [expanded, setExpanded] = useState(false)

  return (
    <div className="rounded-md border border-border bg-obsidian/80">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-xs hover:bg-surface/60 focus:outline-none focus:ring-1 focus:ring-amber-accent/40"
      >
        <StepIcon status={step.status} />
        <span className="font-mono font-medium text-amber-soft">{step.tool}</span>
        <span className="truncate text-zinc-400">{step.expectedOutcome}</span>
        <span className="ml-auto text-zinc-500">
          {expanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        </span>
      </button>

      {expanded && (
        <div className="space-y-2 border-t border-border px-3 py-2 text-xs">
          <div>
            <div className="mb-1 text-[10px] uppercase tracking-wider text-zinc-500">Arguments</div>
            <pre className="overflow-x-auto rounded bg-charcoal p-2 font-mono text-[11px] text-zinc-300">
              {JSON.stringify(step.args, null, 2)}
            </pre>
          </div>
          {step.evidence && (
            <div className="text-emerald-300/90">
              <span className="text-zinc-500">Evidence: </span>
              {step.evidence}
            </div>
          )}
          {typeof step.result?.image_data_url === 'string' && (
            <div>
              <div className="mb-1 text-[10px] uppercase tracking-wider text-zinc-500">
                Captured Screenshot
              </div>
              <img
                src={step.result.image_data_url}
                alt={`Screenshot captured by ${step.tool}`}
                className="max-h-40 rounded border border-border object-contain"
              />
            </div>
          )}
          {step.error && (
            <div className="text-red-300">
              <span className="text-zinc-500">Error: </span>
              {step.error}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

interface TaskTimelineProps {
  goal: string | null
  model: string | null
  steps: TimelineStep[]
  open: boolean
  onToggle: () => void
}

export function TaskTimeline({
  goal,
  model,
  steps,
  open,
  onToggle
}: TaskTimelineProps): React.JSX.Element | null {
  if (steps.length === 0) return null

  return (
    <section className="border-t border-border bg-charcoal/80">
      <button
        type="button"
        onClick={onToggle}
        className="flex w-full items-center justify-between px-4 py-2 text-xs text-zinc-300 hover:bg-surface/40 focus:outline-none"
      >
        <div className="flex items-center gap-2">
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
          <span className="font-medium">Task Plan</span>
          {goal && <span className="text-zinc-400">— {goal}</span>}
        </div>
        <div className="flex items-center gap-2 text-[11px] text-zinc-500">
          {model && <span className="font-mono">{model}</span>}
          <span>{steps.length} step(s)</span>
        </div>
      </button>

      {open && (
        <div className="max-h-48 space-y-1.5 overflow-y-auto px-4 pb-3">
          {steps.map((step) => (
            <StepCard key={step.id} step={step} />
          ))}
        </div>
      )}
    </section>
  )
}
