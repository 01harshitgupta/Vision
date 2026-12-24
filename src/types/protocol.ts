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

export const PermissionTierSchema = z.enum([
  'read',
  'write',
  'destructive',
  'network',
  'terminal'
])
export type PermissionTier = z.infer<typeof PermissionTierSchema>

export const ToolSpecSchema = z.object({
  name: z.string(),
  description: z.string(),
  parameters: z.record(z.unknown()),
  permission_tier: PermissionTierSchema,
  timeout_seconds: z.number()
})
export type ToolSpec = z.infer<typeof ToolSpecSchema>

export const PermissionDecisionResponseSchema = z.object({
  request_id: z.string(),
  resolved: z.boolean(),
  approved: z.boolean()
})
export type PermissionDecisionResponse = z.infer<typeof PermissionDecisionResponseSchema>

export const AuditLogEntrySchema = z.object({
  id: z.number(),
  timestamp: z.string(),
  actor: z.string(),
  action: z.string(),
  target: z.string().nullable().optional(),
  permission_tier: z.string().nullable().optional(),
  approved_by_user: z.boolean().nullable().optional(),
  result: z.string().nullable().optional(),
  details: z.record(z.unknown()).default({})
})
export type AuditLogEntry = z.infer<typeof AuditLogEntrySchema>

export interface PermissionRequestItem {
  requestId: string
  taskId: string
  stepId: string
  tool: string
  args: Record<string, unknown>
  tier: PermissionTier
  reason: string
  allowForTaskSupported: boolean
  timeoutSeconds: number
}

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

export const VoiceStatusSchema = z.object({
  stt: z.object({
    engine: z.string(),
    available: z.boolean(),
    model: z.string().optional(),
    loaded: z.boolean().optional()
  }),
  tts: z.object({
    engine: z.string(),
    available: z.boolean(),
    piper_model: z.string().nullable().optional()
  }),
  wakeword: z.object({
    enabled: z.boolean(),
    engine: z.string(),
    available: z.boolean()
  })
})
export type VoiceStatus = z.infer<typeof VoiceStatusSchema>

export const TranscriptionResponseSchema = z.object({
  text: z.string(),
  language: z.string().nullable().optional(),
  duration_seconds: z.number(),
  speech_detected: z.boolean()
})
export type TranscriptionResponse = z.infer<typeof TranscriptionResponseSchema>

export const AgentModeSchema = z.enum(['default', 'developer', 'research'])
export type AgentMode = z.infer<typeof AgentModeSchema>

export const MemoryNoteSchema = z.object({
  id: z.string(),
  kind: z.string(),
  content: z.string(),
  source_task_id: z.string().nullable().optional(),
  created_at: z.string(),
  updated_at: z.string()
})
export type MemoryNote = z.infer<typeof MemoryNoteSchema>

export const WorkflowSchema = z.object({
  id: z.string(),
  name: z.string(),
  description: z.string().default(''),
  steps: z.array(z.record(z.unknown())),
  created_at: z.string()
})
export type WorkflowItem = z.infer<typeof WorkflowSchema>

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
