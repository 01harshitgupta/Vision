import { describe, expect, it, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { StatusPill } from '@/components/StatusPill'
import { ChatInput } from '@/components/ChatInput'
import { EmergencyStopButton } from '@/components/EmergencyStopButton'
import { ApprovalDialog } from '@/components/ApprovalDialog'
import { AuditLogViewer } from '@/components/AuditLogViewer'
import { VoiceButton } from '@/components/VoiceButton'
import { MemoryPanel } from '@/components/MemoryPanel'
import { SettingsPanel } from '@/components/SettingsPanel'
import { encodePcm16Wav } from '@/lib/audio'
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

  it('renders ApprovalDialog and dispatches Approve/Allow/Deny decisions', () => {
    const calls: Array<[boolean, boolean]> = []
    render(
      <ApprovalDialog
        request={{
          requestId: 'req-1',
          taskId: 't-1',
          stepId: 's-1',
          tool: 'type_text',
          args: { text: 'hello' },
          tier: 'write',
          reason: 'Type greeting into Notepad',
          allowForTaskSupported: true,
          timeoutSeconds: 120
        }}
        onDecide={(approved, allowForTask) => calls.push([approved, allowForTask])}
      />
    )

    expect(screen.getByRole('dialog')).toBeInTheDocument()
    fireEvent.click(screen.getByText('Deny'))
    fireEvent.click(screen.getByText('Allow for Task'))
    fireEvent.click(screen.getByText('Approve Once'))
    expect(calls).toEqual([
      [false, false],
      [true, true],
      [true, false]
    ])
  })

  it('renders AuditLogViewer entries from backend', () => {
    render(
      <AuditLogViewer
        open={true}
        entries={[
          {
            id: 1,
            timestamp: '2026-12-24T00:00:00Z',
            actor: 'agent',
            action: 'launch_app',
            target: 'step_1',
            permission_tier: 'read',
            result: 'success',
            details: {}
          }
        ]}
        onRefresh={() => undefined}
        onClose={() => undefined}
      />
    )

    expect(screen.getByLabelText('Audit log viewer')).toBeInTheDocument()
    expect(screen.getByText('launch_app')).toBeInTheDocument()
    expect(screen.getByText('success')).toBeInTheDocument()
  })

  it('renders VoiceButton states and toggles cleanly', () => {
    let toggled = 0
    const { rerender } = render(
      <VoiceButton listening={false} onToggle={() => (toggled += 1)} />
    )
    fireEvent.click(screen.getByLabelText('Start voice command'))
    expect(toggled).toBe(1)

    rerender(<VoiceButton listening={true} onToggle={() => (toggled += 1)} />)
    const stopBtn = screen.getByLabelText('Stop recording')
    expect(stopBtn).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(stopBtn)
    expect(toggled).toBe(2)

    rerender(<VoiceButton listening={false} transcribing={true} onToggle={() => undefined} />)
    expect(screen.getByLabelText('Transcribing audio')).toBeDisabled()
  })

  it('encodes PCM16 mono WAV with valid RIFF/WAVE header', async () => {
    const samples = new Float32Array([0, 0.25, -0.25, 0.5])
    const blob = encodePcm16Wav(samples, 16000)
    expect(blob.type).toBe('audio/wav')
    expect(blob.size).toBe(44 + samples.length * 2)
    const buffer = await new Promise<ArrayBuffer>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result as ArrayBuffer)
      reader.onerror = () => reject(reader.error)
      reader.readAsArrayBuffer(blob)
    })
    const header = new Uint8Array(buffer, 0, 12)
    const riff = String.fromCharCode(...header.slice(0, 4))
    const wave = String.fromCharCode(...header.slice(8, 12))
    expect(riff).toBe('RIFF')
    expect(wave).toBe('WAVE')
  })

  it('renders MemoryPanel notes, adds note, and triggers workflow run', () => {
    let added = ''
    let ranId = ''
    render(
      <MemoryPanel
        open={true}
        notes={[
          {
            id: 'n1',
            kind: 'fact',
            content: 'Repo is Vision',
            created_at: '2026-12-24T00:00:00Z',
            updated_at: '2026-12-24T00:00:00Z'
          }
        ]}
        workflows={[
          {
            id: 'w1',
            name: 'Echo Test',
            description: 'Quick echo',
            steps: [{ id: 's1', tool: 'echo' }],
            created_at: '2026-12-24T00:00:00Z'
          }
        ]}
        onAddNote={(c) => (added = c)}
        onDeleteNote={() => undefined}
        onRunWorkflow={(id) => (ranId = id)}
        onDeleteWorkflow={() => undefined}
        onRefresh={() => undefined}
        onClose={() => undefined}
      />
    )
    expect(screen.getByText('Repo is Vision')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Memory note content'), {
      target: { value: 'Use concise replies' }
    })
    fireEvent.click(screen.getByLabelText('Save memory note'))
    expect(added).toBe('Use concise replies')

    fireEvent.click(screen.getByLabelText('Run workflow Echo Test'))
    expect(ranId).toBe('w1')
  })

  it('renders SettingsPanel and saves language/privacy preferences', () => {
    let saved: Record<string, unknown> | null = null
    render(
      <SettingsPanel
        open={true}
        settings={{
          stt_language_mode: 'auto',
          response_language: 'auto',
          whisper_model: 'base',
          online_tts_enabled: false,
          wake_phrases: ['hey jarvis', 'jarvis suno'],
          exit_phrases: ['goodbye jarvis'],
          conversation_timeout_seconds: 45,
          continuous_mode_enabled: true,
          auto_speak: true
        }}
        onSave={(patch) => (saved = patch)}
        onClose={() => undefined}
      />
    )

    fireEvent.change(screen.getByLabelText('Speech recognition language'), {
      target: { value: 'hinglish' }
    })
    fireEvent.change(screen.getByLabelText('Voice response language'), {
      target: { value: 'hi' }
    })
    fireEvent.click(screen.getByLabelText('Enable optional online edge-tts'))
    fireEvent.click(screen.getByText('Save Settings'))

    expect(saved).toMatchObject({
      stt_language_mode: 'hinglish',
      response_language: 'hi',
      online_tts_enabled: true
    })
  })
})
