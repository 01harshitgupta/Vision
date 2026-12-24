import {
  AuditLogEntrySchema,
  CancelResponseSchema,
  CommandResponseSchema,
  HealthResponseSchema,
  JarvisSettingsSchema,
  MemoryNoteSchema,
  PermissionDecisionResponseSchema,
  ToolSpecSchema,
  TranscriptionResponseSchema,
  VoiceStatusSchema,
  WorkflowSchema,
  type AgentMode,
  type AuditLogEntry,
  type CancelResponse,
  type CommandResponse,
  type HealthResponse,
  type JarvisSettings,
  type MemoryNote,
  type PermissionDecisionResponse,
  type ToolSpec,
  type TranscriptionResponse,
  type VoiceStatus,
  type WorkflowItem
} from '@/types/protocol'
import { z } from 'zod'

async function parseJsonOrThrow(response: Response): Promise<unknown> {
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = (await response.json()) as { detail?: string }
      if (body.detail) detail = body.detail
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(detail || `HTTP ${response.status}`)
  }
  return response.json()
}

export class JarvisApiClient {
  constructor(private readonly baseUrl: string) {}

  async getHealth(): Promise<HealthResponse> {
    const res = await fetch(`${this.baseUrl}/health`)
    const data = await parseJsonOrThrow(res)
    return HealthResponseSchema.parse(data)
  }

  async listTools(): Promise<ToolSpec[]> {
    const res = await fetch(`${this.baseUrl}/tools`)
    const data = await parseJsonOrThrow(res)
    return z.array(ToolSpecSchema).parse(data)
  }

  async submitCommand(
    instruction: string,
    mode: AgentMode = 'default',
    conversationId?: string,
    language = 'auto'
  ): Promise<CommandResponse> {
    const res = await fetch(`${this.baseUrl}/commands`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        instruction,
        mode,
        conversation_id: conversationId ?? null,
        language
      })
    })
    const data = await parseJsonOrThrow(res)
    return CommandResponseSchema.parse(data)
  }

  async cancelTask(taskId: string): Promise<CancelResponse> {
    const res = await fetch(`${this.baseUrl}/tasks/${encodeURIComponent(taskId)}/cancel`, {
      method: 'POST'
    })
    const data = await parseJsonOrThrow(res)
    return CancelResponseSchema.parse(data)
  }

  async submitPermissionDecision(
    requestId: string,
    approved: boolean,
    allowForTask = false
  ): Promise<PermissionDecisionResponse> {
    const res = await fetch(
      `${this.baseUrl}/permissions/${encodeURIComponent(requestId)}/decision`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ approved, allow_for_task: allowForTask })
      }
    )
    const data = await parseJsonOrThrow(res)
    return PermissionDecisionResponseSchema.parse(data)
  }

  async getAuditLog(limit = 50): Promise<AuditLogEntry[]> {
    const res = await fetch(`${this.baseUrl}/audit?limit=${encodeURIComponent(String(limit))}`)
    const data = await parseJsonOrThrow(res)
    return z.array(AuditLogEntrySchema).parse(data)
  }

  async getVoiceStatus(): Promise<VoiceStatus> {
    const res = await fetch(`${this.baseUrl}/voice/status`)
    const data = await parseJsonOrThrow(res)
    return VoiceStatusSchema.parse(data)
  }

  async transcribeAudio(wavBlob: Blob): Promise<TranscriptionResponse> {
    const res = await fetch(`${this.baseUrl}/voice/transcribe`, {
      method: 'POST',
      headers: { 'Content-Type': 'audio/wav' },
      body: wavBlob
    })
    const data = await parseJsonOrThrow(res)
    return TranscriptionResponseSchema.parse(data)
  }

  async synthesizeSpeech(text: string, language?: string): Promise<Blob> {
    const res = await fetch(`${this.baseUrl}/voice/speak`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(language ? { text, language } : { text })
    })
    if (!res.ok) {
      let detail = res.statusText
      try {
        const body = (await res.json()) as { detail?: string }
        if (body.detail) detail = body.detail
      } catch {
        // ignore non-JSON body
      }
      throw new Error(detail || `HTTP ${res.status}`)
    }
    return res.blob()
  }

  async interruptVoice(lang = 'en'): Promise<{ cancelled: boolean; reply: string }> {
    const res = await fetch(`${this.baseUrl}/voice/interrupt?lang=${encodeURIComponent(lang)}`, {
      method: 'POST'
    })
    return (await parseJsonOrThrow(res)) as { cancelled: boolean; reply: string }
  }

  async getSettings(): Promise<JarvisSettings> {
    const res = await fetch(`${this.baseUrl}/settings`)
    const data = await parseJsonOrThrow(res)
    return JarvisSettingsSchema.parse(data)
  }

  async updateSettings(patch: Partial<JarvisSettings>): Promise<JarvisSettings> {
    const res = await fetch(`${this.baseUrl}/settings`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch)
    })
    const data = await parseJsonOrThrow(res)
    return JarvisSettingsSchema.parse(data)
  }

  async listMemoryNotes(): Promise<MemoryNote[]> {
    const res = await fetch(`${this.baseUrl}/memory/notes`)
    const data = await parseJsonOrThrow(res)
    return z.array(MemoryNoteSchema).parse(data)
  }

  async createMemoryNote(content: string, kind = 'fact'): Promise<MemoryNote> {
    const res = await fetch(`${this.baseUrl}/memory/notes`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content, kind })
    })
    const data = await parseJsonOrThrow(res)
    return MemoryNoteSchema.parse(data)
  }

  async deleteMemoryNote(noteId: string): Promise<void> {
    const res = await fetch(`${this.baseUrl}/memory/notes/${encodeURIComponent(noteId)}`, {
      method: 'DELETE'
    })
    await parseJsonOrThrow(res)
  }

  async listWorkflows(): Promise<WorkflowItem[]> {
    const res = await fetch(`${this.baseUrl}/workflows`)
    const data = await parseJsonOrThrow(res)
    return z.array(WorkflowSchema).parse(data)
  }

  async runWorkflow(workflowId: string): Promise<CommandResponse> {
    const res = await fetch(`${this.baseUrl}/workflows/${encodeURIComponent(workflowId)}/run`, {
      method: 'POST'
    })
    const data = await parseJsonOrThrow(res)
    return CommandResponseSchema.parse(data)
  }

  async deleteWorkflow(workflowId: string): Promise<void> {
    const res = await fetch(`${this.baseUrl}/workflows/${encodeURIComponent(workflowId)}`, {
      method: 'DELETE'
    })
    await parseJsonOrThrow(res)
  }
}
