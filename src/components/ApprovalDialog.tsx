import React from 'react'
import { ShieldAlert } from 'lucide-react'
import type { PermissionRequestItem } from '@/types/protocol'

interface ApprovalDialogProps {
  request: PermissionRequestItem | null
  busy?: boolean
  onDecide: (approved: boolean, allowForTask: boolean) => void
}

export function ApprovalDialog({
  request,
  busy = false,
  onDecide
}: ApprovalDialogProps): React.JSX.Element | null {
  if (!request) return null

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="approval-dialog-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
    >
      <div className="w-full max-w-lg rounded-lg border border-orange-500/40 bg-charcoal shadow-2xl">
        <div className="flex items-center gap-3 border-b border-border px-5 py-4">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-orange-500/40 bg-orange-500/15 text-orange-300">
            <ShieldAlert className="h-5 w-5" />
          </div>
          <div>
            <h2 id="approval-dialog-title" className="text-sm font-semibold text-zinc-100">
              Permission Required
            </h2>
            <p className="text-xs text-zinc-400">
              JARVIS wants to run{' '}
              <span className="font-mono font-medium text-amber-soft">{request.tool}</span>
            </p>
          </div>
          <span className="ml-auto rounded border border-orange-500/40 bg-orange-500/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-orange-300">
            {request.tier}
          </span>
        </div>

        <div className="space-y-3 px-5 py-4 text-xs">
          <div>
            <div className="mb-1 text-[10px] uppercase tracking-wider text-zinc-500">Reason</div>
            <p className="text-sm text-zinc-200">{request.reason}</p>
          </div>

          <div>
            <div className="mb-1 text-[10px] uppercase tracking-wider text-zinc-500">Arguments</div>
            <pre className="max-h-48 overflow-auto rounded-md border border-border bg-obsidian p-3 font-mono text-[11px] text-zinc-300">
              {JSON.stringify(request.args, null, 2)}
            </pre>
          </div>

          <p className="text-[11px] text-zinc-500">
            Auto-denies after {Math.round(request.timeoutSeconds)}s if no action is taken.
          </p>
        </div>

        <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border px-5 py-3">
          <button
            type="button"
            disabled={busy}
            onClick={() => onDecide(false, false)}
            className="rounded-md border border-red-500/40 bg-red-600/15 px-3.5 py-1.5 text-xs font-medium text-red-200 hover:bg-red-600/25 focus:outline-none focus:ring-2 focus:ring-red-400/50 disabled:opacity-50"
          >
            Deny
          </button>

          {request.allowForTaskSupported && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onDecide(true, true)}
              className="rounded-md border border-amber-accent/40 bg-amber-accent/15 px-3.5 py-1.5 text-xs font-medium text-amber-soft hover:bg-amber-accent/25 focus:outline-none focus:ring-2 focus:ring-amber-accent/50 disabled:opacity-50"
            >
              Allow for Task
            </button>
          )}

          <button
            type="button"
            disabled={busy}
            onClick={() => onDecide(true, false)}
            className="rounded-md border border-emerald-500/40 bg-emerald-600/20 px-3.5 py-1.5 text-xs font-semibold text-emerald-200 hover:bg-emerald-600/30 focus:outline-none focus:ring-2 focus:ring-emerald-400/50 disabled:opacity-50"
          >
            Approve Once
          </button>
        </div>
      </div>
    </div>
  )
}
