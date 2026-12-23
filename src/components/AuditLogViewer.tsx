import React from 'react'
import { History, RefreshCw, X } from 'lucide-react'
import type { AuditLogEntry } from '@/types/protocol'

interface AuditLogViewerProps {
  open: boolean
  entries: AuditLogEntry[]
  loading?: boolean
  onRefresh: () => void
  onClose: () => void
}

export function AuditLogViewer({
  open,
  entries,
  loading = false,
  onRefresh,
  onClose
}: AuditLogViewerProps): React.JSX.Element | null {
  if (!open) return null

  return (
    <aside
      aria-label="Audit log viewer"
      className="flex w-80 shrink-0 flex-col border-l border-border bg-charcoal"
    >
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-300">
          <History className="h-3.5 w-3.5 text-amber-soft" />
          Audit Log
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            aria-label="Refresh audit log"
            className="rounded p-1 text-zinc-400 hover:bg-surface hover:text-zinc-200 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close audit log"
            className="rounded p-1 text-zinc-400 hover:bg-surface hover:text-zinc-200"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="flex-1 space-y-2 overflow-y-auto p-3 text-xs">
        {entries.length === 0 ? (
          <p className="py-6 text-center text-zinc-500">No audit entries recorded yet.</p>
        ) : (
          entries.map((entry) => (
            <div key={entry.id} className="rounded-md border border-border bg-obsidian/80 p-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono font-medium text-amber-soft">{entry.action}</span>
                {entry.result && (
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${
                      entry.result === 'success' ||
                      entry.result === 'accepted' ||
                      entry.result.includes('approved')
                        ? 'bg-emerald-500/15 text-emerald-300'
                        : entry.result === 'failed' || entry.result.includes('denied')
                          ? 'bg-red-500/15 text-red-300'
                          : 'bg-surface text-zinc-400'
                    }`}
                  >
                    {entry.result}
                  </span>
                )}
              </div>
              <div className="mt-1 flex items-center justify-between text-[10px] text-zinc-500">
                <span>
                  {entry.actor}
                  {entry.permission_tier ? ` · ${entry.permission_tier}` : ''}
                </span>
                <span>{new Date(entry.timestamp).toLocaleTimeString()}</span>
              </div>
              {entry.target && (
                <div className="mt-1 truncate font-mono text-[10px] text-zinc-400">
                  {entry.target}
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </aside>
  )
}
