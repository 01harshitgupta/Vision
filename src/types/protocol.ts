import { z } from 'zod'

export const AgentStateSchema = z.enum([
  'Idle',
  'Listening',
  'Thinking',
  'Planning',
  'Executing',
  'WaitingPermission',
  'Completed',
  'Failed',
  'Cancelled'
])
export type AgentState = z.infer<typeof AgentStateSchema>

export const StepStatusSchema = z.enum(['pending', 'running', 'success', 'failed', 'skipped'])
export type StepStatus = z.infer<typeof StepStatusSchema>

export const TaskStatusSchema = z.enum(['planned', 'running', 'completed', 'failed', 'cancelled'])
export type TaskStatus = z.infer<typeof TaskStatusSchema>

export const OllamaStatusSchema = z.object({
  reachable: z.boolean(),
  base_url: z.string(),
  configured_model: z.string(),
  model_available: z.boolean(),
  active_model: z.string().nullable().optional(),
  available_models: z.array(z.string()).default([]),
  error: z.string().nullable().optional()
})
export type OllamaStatus = z.infer<typeof OllamaStatusSchema>

export const HealthResponseSchema = z.object({
  status: z.string(),
  version: z.string(),
  agent_state: AgentStateSchema,
  active_task_id: z.string().nullable().optional(),
  ollama: OllamaStatusSchema
})
export type HealthResponse = z.infer<typeof HealthResponseSchema>

export const ToolSpecSchema = z.object({
  name: z.string(),
  description: z.string(),
  parameters: z.record(z.unknown()),
  permission_tier: z.enum(['read', 'write', 'destructive', 'network', 'terminal']),
  timeout_seconds: z.number()
})
export type ToolSpec = z.infer<typeof ToolSpecSchema>

export const CommandResponseSchema = z.object({
  task_id: z.string(),
  status: TaskStatusSchema
})
export type CommandResponse = z.infer<typeof CommandResponseSchema>

export const CancelResponseSchema = z.object({
  task_id: z.string(),
  cancelled: z.boolean(),
  status: TaskStatusSchema
})
export type CancelResponse = z.infer<typeof CancelResponseSchema>

export const WSEventSchema = z.object({
  type: z.string(),
  payload: z.record(z.unknown()),
  timestamp: z.string().optional()
})
export type WSEvent = z.infer<typeof WSEventSchema>

export interface TimelineStep {
  id: string
  tool: string
  args: Record<string, unknown>
  expectedOutcome: string
  status: StepStatus
  result?: Record<string, unknown>
  evidence?: string | null
  error?: string | null
}

export interface ChatEntry {
  id: string
  role: 'user' | 'assistant' | 'error'
  content: string
  timestamp: string
  taskId?: string
}

export interface JarvisRuntimeConfig {
  backendUrl: string
  wsUrl: string
}

declare global {
  interface Window {
    jarvis?: {
      getConfig: () => Promise<JarvisRuntimeConfig>
    }
  }
}
