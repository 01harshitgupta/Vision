import {
  AuditLogEntrySchema,
  CancelResponseSchema,
  CommandResponseSchema,
  HealthResponseSchema,
  PermissionDecisionResponseSchema,
  ToolSpecSchema,
  TranscriptionResponseSchema,
  VoiceStatusSchema,
  type AuditLogEntry,
  type CancelResponse,
  type CommandResponse,
  type HealthResponse,
  type PermissionDecisionResponse,
  type ToolSpec,
  type TranscriptionResponse,
  type VoiceStatus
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

  async submitCommand(instruction: string): Promise<CommandResponse> {
    const res = await fetch(`${this.baseUrl}/commands`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ instruction })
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

  async synthesizeSpeech(text: string): Promise<Blob> {
    const res = await fetch(`${this.baseUrl}/voice/speak`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text })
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
}
