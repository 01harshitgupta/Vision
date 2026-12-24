import React, { useState, type FormEvent } from 'react'
import { Brain, Play, Plus, RefreshCw, Trash2, Workflow, X } from 'lucide-react'
import type { MemoryNote, WorkflowItem } from '@/types/protocol'

interface MemoryPanelProps {
  open: boolean
  notes: MemoryNote[]
  workflows: WorkflowItem[]
  loading?: boolean
  onAddNote: (content: string, kind: string) => void
  onDeleteNote: (id: string) => void
  onRunWorkflow: (id: string) => void
  onDeleteWorkflow: (id: string) => void
  onRefresh: () => void
  onClose: () => void
}

export function MemoryPanel({
  open,
  notes,
  workflows,
  loading = false,
  onAddNote,
  onDeleteNote,
  onRunWorkflow,
  onDeleteWorkflow,
  onRefresh,
  onClose
}: MemoryPanelProps): React.JSX.Element | null {
  const [content, setContent] = useState('')
  const [kind, setKind] = useState('fact')

  if (!open) return null

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    const trimmed = content.trim()
    if (!trimmed) return
    onAddNote(trimmed, kind)
    setContent('')
  }

  return (
    <aside
      aria-label="Memory and workflows panel"
      className="flex w-80 shrink-0 flex-col border-l border-border bg-charcoal"
    >
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-300">
          <Brain className="h-3.5 w-3.5 text-amber-soft" />
          Memory &amp; Workflows
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            aria-label="Refresh memory"
            className="rounded p-1 text-zinc-400 hover:bg-surface hover:text-zinc-200 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close memory panel"
            className="rounded p-1 text-zinc-400 hover:bg-surface hover:text-zinc-200"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="flex-1 space-y-5 overflow-y-auto p-3 text-xs">
        {/* Add Note */}
        <form onSubmit={handleSubmit} className="space-y-2 rounded-md border border-border bg-obsidian/70 p-2.5">
          <div className="flex items-center justify-between">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
              Add Memory Note
            </span>
            <select
              value={kind}
              onChange={(e) => setKind(e.target.value)}
              aria-label="Memory note kind"
              className="rounded border border-border bg-charcoal px-1.5 py-0.5 text-[10px] text-zinc-300"
            >
              <option value="fact">fact</option>
              <option value="preference">preference</option>
              <option value="workflow_hint">workflow_hint</option>
            </select>
          </div>
          <div className="flex gap-1.5">
            <input
              type="text"
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="e.g. Prefer dark mode reports"
              aria-label="Memory note content"
              className="min-w-0 flex-1 rounded border border-border bg-charcoal px-2 py-1 text-xs text-zinc-100 placeholder-zinc-500 focus:border-amber-accent/60 focus:outline-none"
            />
            <button
              type="submit"
              disabled={!content.trim()}
              aria-label="Save memory note"
              className="rounded border border-amber-accent/40 bg-amber-accent/15 px-2 py-1 text-amber-soft hover:bg-amber-accent/25 disabled:opacity-40"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </div>
        </form>

        {/* Notes List */}
        <div>
          <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
            Notes ({notes.length})
          </div>
          {notes.length === 0 ? (
            <p className="text-zinc-500">No saved memory notes yet.</p>
          ) : (
            <div className="space-y-1.5">
              {notes.map((note) => (
                <div
                  key={note.id}
                  className="flex items-start justify-between gap-2 rounded-md border border-border bg-obsidian/80 p-2"
                >
                  <div className="min-w-0">
                    <span className="inline-block rounded bg-surface px-1 py-0.5 text-[9px] uppercase text-amber-soft">
                      {note.kind}
                    </span>
                    <p className="mt-1 break-words text-zinc-200">{note.content}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onDeleteNote(note.id)}
                    aria-label={`Delete note ${note.id}`}
                    className="shrink-0 rounded p-1 text-zinc-500 hover:bg-red-500/15 hover:text-red-300"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Reusable Workflows */}
        <div>
          <div className="mb-2 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
            <Workflow className="h-3 w-3 text-amber-soft" />
            Workflows ({workflows.length})
          </div>
          {workflows.length === 0 ? (
            <p className="text-zinc-500">No saved workflows yet.</p>
          ) : (
            <div className="space-y-1.5">
              {workflows.map((wf) => (
                <div
                  key={wf.id}
                  className="rounded-md border border-border bg-obsidian/80 p-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-zinc-200">{wf.name}</span>
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => onRunWorkflow(wf.id)}
                        aria-label={`Run workflow ${wf.name}`}
                        className="rounded bg-emerald-500/15 p-1 text-emerald-300 hover:bg-emerald-500/25"
                      >
                        <Play className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => onDeleteWorkflow(wf.id)}
                        aria-label={`Delete workflow ${wf.name}`}
                        className="rounded p-1 text-zinc-500 hover:bg-red-500/15 hover:text-red-300"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                  {wf.description && <p className="mt-1 text-[11px] text-zinc-400">{wf.description}</p>}
                  <p className="mt-1 font-mono text-[10px] text-zinc-500">
                    {wf.steps.length} step(s)
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </aside>
  )
}
