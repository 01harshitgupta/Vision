import { describe, expect, it, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { StatusPill } from '@/components/StatusPill'
import { ChatInput } from '@/components/ChatInput'
import { EmergencyStopButton } from '@/components/EmergencyStopButton'
import { useJarvisStore } from '@/stores/useJarvisStore'

describe('JARVIS Phase 1 UI & Store', () => {
  beforeEach(() => {
    useJarvisStore.getState().reset()
  })

  it('renders StatusPill with accessible status text', () => {
    render(<StatusPill state="Executing" />)
    expect(screen.getByRole('status')).toHaveTextContent('Executing')
  })

  it('submits trimmed commands via ChatInput and clears input', () => {
    let submitted = ''
    render(<ChatInput onSubmit={(val) => (submitted = val)} />)
    const input = screen.getByLabelText('Command input')
    fireEvent.change(input, { target: { value: '  open notepad  ' } })
    fireEvent.click(screen.getByLabelText('Send command'))
    expect(submitted).toBe('open notepad')
    expect((input as HTMLInputElement).value).toBe('')
  })

  it('enables EmergencyStopButton only when a task is active', () => {
    let stopped = false
    const { rerender } = render(
      <EmergencyStopButton active={false} onStop={() => (stopped = true)} />
    )
    const btn = screen.getByLabelText('Emergency stop current task')
    expect(btn).toBeDisabled()

    rerender(<EmergencyStopButton active={true} onStop={() => (stopped = true)} />)
    expect(btn).not.toBeDisabled()
    fireEvent.click(btn)
    expect(stopped).toBe(true)
  })

  it('updates timeline and chat messages from WebSocket events', () => {
    const store = useJarvisStore.getState()
    store.handleWSEvent({
      type: 'plan',
      payload: {
        task_id: 't-1',
        goal: 'Open Notepad',
        model: 'qwen2.5:3b-instruct',
        steps: [
          {
            id: 'step_1',
            tool_name: 'launch_app',
            args: { app_name: 'notepad' },
            expected_outcome: 'Notepad opens'
          }
        ]
      }
    })
    store.handleWSEvent({
      type: 'step_start',
      payload: { task_id: 't-1', step_id: 'step_1' }
    })
    expect(useJarvisStore.getState().timeline[0].status).toBe('running')

    store.handleWSEvent({
      type: 'step_result',
      payload: {
        task_id: 't-1',
        step_id: 'step_1',
        success: true,
        evidence: 'Launched notepad (PID 1234).'
      }
    })
    store.handleWSEvent({
      type: 'assistant_message',
      payload: { task_id: 't-1', content: 'Opened notepad (PID 1234).' }
    })
    store.handleWSEvent({
      type: 'task_complete',
      payload: { task_id: 't-1', status: 'completed' }
    })

    const state = useJarvisStore.getState()
    expect(state.timeline[0].status).toBe('success')
    expect(state.messages[0].content).toBe('Opened notepad (PID 1234).')
    expect(state.activeTaskId).toBeNull()
  })
})
