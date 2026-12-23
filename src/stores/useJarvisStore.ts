import { create } from 'zustand'
import {
  AgentStateSchema,
  type AgentState,
  type ChatEntry,
  type HealthResponse,
  type TimelineStep,
  type ToolSpec,
  type WSEvent
} from '@/types/protocol'

interface JarvisStore {
  backendConnected: boolean
  wsConnected: boolean
  agentState: AgentState
  statusMessage: string
  activeTaskId: string | null
  activeGoal: string | null
  activeModel: string | null
  health: HealthResponse | null
  tools: ToolSpec[]
  messages: ChatEntry[]
  timeline: TimelineStep[]
  timelineOpen: boolean
  isSubmitting: boolean

  setBackendConnected: (connected: boolean) => void
  setWsConnected: (connected: boolean) => void
  setHealth: (health: HealthResponse | null) => void
  setTools: (tools: ToolSpec[]) => void
  setSubmitting: (submitting: boolean) => void
  setTimelineOpen: (open: boolean) => void
  setActiveTaskId: (taskId: string | null) => void
  addUserMessage: (content: string) => void
  addErrorMessage: (content: string, taskId?: string) => void
  handleWSEvent: (event: WSEvent) => void
  reset: () => void
}

function makeId(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

export const useJarvisStore = create<JarvisStore>((set) => ({
  backendConnected: false,
  wsConnected: false,
  agentState: 'Idle',
  statusMessage: 'Ready',
  activeTaskId: null,
  activeGoal: null,
  activeModel: null,
  health: null,
  tools: [],
  messages: [],
  timeline: [],
  timelineOpen: true,
  isSubmitting: false,

  setBackendConnected: (connected) => set({ backendConnected: connected }),
  setWsConnected: (connected) => set({ wsConnected: connected }),
  setHealth: (health) =>
    set((state) => ({
      health,
      backendConnected: health !== null,
      agentState: health ? health.agent_state : state.agentState,
      activeTaskId: health ? (health.active_task_id ?? null) : state.activeTaskId
    })),
  setTools: (tools) => set({ tools }),
  setSubmitting: (isSubmitting) => set({ isSubmitting }),
  setTimelineOpen: (timelineOpen) => set({ timelineOpen }),
  setActiveTaskId: (activeTaskId) => set({ activeTaskId }),

  addUserMessage: (content) =>
    set((state) => ({
      messages: [
        ...state.messages,
        {
          id: makeId(),
          role: 'user',
          content,
          timestamp: new Date().toISOString()
        }
      ],
      timeline: [],
      activeGoal: null
    })),

  addErrorMessage: (content, taskId) =>
    set((state) => ({
      messages: [
        ...state.messages,
        {
          id: makeId(),
          role: 'error',
          content,
          timestamp: new Date().toISOString(),
          taskId
        }
      ]
    })),

  handleWSEvent: (event) => {
    const p = event.payload
    switch (event.type) {
      case 'status': {
        const parsedState = AgentStateSchema.safeParse(p.state)
        const taskId = typeof p.task_id === 'string' ? p.task_id : null
        set((state) => ({
          agentState: parsedState.success ? parsedState.data : state.agentState,
          statusMessage: typeof p.message === 'string' ? p.message : state.statusMessage,
          activeTaskId:
            parsedState.success &&
            (parsedState.data === 'Completed' ||
              parsedState.data === 'Failed' ||
              parsedState.data === 'Cancelled' ||
              parsedState.data === 'Idle')
              ? null
              : (taskId ?? state.activeTaskId)
        }))
        break
      }

      case 'plan': {
        const rawSteps = Array.isArray(p.steps) ? p.steps : []
        const steps: TimelineStep[] = rawSteps.map((raw) => {
          const item = raw as Record<string, unknown>
          return {
            id: String(item.id ?? makeId()),
            tool: String(item.tool_name ?? item.tool ?? 'unknown'),
            args:
              item.args && typeof item.args === 'object'
                ? (item.args as Record<string, unknown>)
                : {},
            expectedOutcome: String(item.expected_outcome ?? ''),
            status: 'pending'
          }
        })
        set({
          activeGoal: typeof p.goal === 'string' ? p.goal : null,
          activeModel: typeof p.model === 'string' ? p.model : null,
          activeTaskId: typeof p.task_id === 'string' ? p.task_id : null,
          timeline: steps,
          timelineOpen: true
        })
        break
      }

      case 'step_start': {
        const stepId = String(p.step_id ?? '')
        set((state) => ({
          timeline: state.timeline.map((step) =>
            step.id === stepId ? { ...step, status: 'running' } : step
          )
        }))
        break
      }

      case 'step_result': {
        const stepId = String(p.step_id ?? '')
        const success = Boolean(p.success)
        set((state) => ({
          timeline: state.timeline.map((step) =>
            step.id === stepId
              ? {
                  ...step,
                  status: success ? 'success' : 'failed',
                  result:
                    p.result && typeof p.result === 'object'
                      ? (p.result as Record<string, unknown>)
                      : undefined,
                  evidence: typeof p.evidence === 'string' ? p.evidence : null,
                  error: typeof p.error === 'string' ? p.error : null
                }
              : step
          )
        }))
        break
      }

      case 'assistant_message': {
        const content = typeof p.content === 'string' ? p.content : ''
        if (!content) break
        set((state) => ({
          messages: [
            ...state.messages,
            {
              id: makeId(),
              role: 'assistant',
              content,
              timestamp: event.timestamp ?? new Date().toISOString(),
              taskId: typeof p.task_id === 'string' ? p.task_id : undefined
            }
          ]
        }))
        break
      }

      case 'error': {
        const message = typeof p.message === 'string' ? p.message : 'An unexpected error occurred.'
        set((state) => ({
          messages: [
            ...state.messages,
            {
              id: makeId(),
              role: 'error',
              content: message,
              timestamp: event.timestamp ?? new Date().toISOString(),
              taskId: typeof p.task_id === 'string' ? p.task_id : undefined
            }
          ]
        }))
        break
      }

      case 'task_complete': {
        const status = typeof p.status === 'string' ? p.status : ''
        set((state) => ({
          activeTaskId: null,
          timeline:
            status === 'cancelled'
              ? state.timeline.map((step) =>
                  step.status === 'running'
                    ? { ...step, status: 'failed', error: 'Cancelled by user.' }
                    : step.status === 'pending'
                      ? { ...step, status: 'skipped' }
                      : step
                )
              : state.timeline
        }))
        break
      }

      default:
        break
    }
  },

  reset: () =>
    set({
      messages: [],
      timeline: [],
      activeGoal: null,
      activeTaskId: null,
      statusMessage: 'Ready',
      agentState: 'Idle'
    })
}))
