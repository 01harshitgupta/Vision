import {
  CancelResponseSchema,
  CommandResponseSchema,
  HealthResponseSchema,
  ToolSpecSchema,
  type CancelResponse,
  type CommandResponse,
  type HealthResponse,
  type ToolSpec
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
}
