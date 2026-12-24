import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Brain,
  Cpu,
  History,
  PlugZap,
  Radio,
  Settings,
  ShieldCheck,
  Terminal,
  Volume2,
  VolumeX,
  Wifi,
  WifiOff
} from 'lucide-react'
import { ApprovalDialog } from '@/components/ApprovalDialog'
import { AuditLogViewer } from '@/components/AuditLogViewer'
import { ChatInput } from '@/components/ChatInput'
import { ChatMessage } from '@/components/ChatMessage'
import { EmergencyStopButton } from '@/components/EmergencyStopButton'
import { MemoryPanel } from '@/components/MemoryPanel'
import { SettingsPanel } from '@/components/SettingsPanel'
import { StatusPill } from '@/components/StatusPill'
import { TaskTimeline } from '@/components/TaskTimeline'
import { VoiceButton } from '@/components/VoiceButton'
import { JarvisApiClient } from '@/lib/api'
import { AudioRecorder, ContinuousVoiceLoop, SpeechPlayer } from '@/lib/audio'
import { JarvisWSClient } from '@/lib/ws'
import { useJarvisStore } from '@/stores/useJarvisStore'
import type { AgentMode, JarvisSettings } from '@/types/protocol'

const DEFAULT_BACKEND_URL = 'http://127.0.0.1:8765'
const DEFAULT_WS_URL = 'ws://127.0.0.1:8765/ws'

export function App(): React.JSX.Element {
  const {
    backendConnected,
    wsConnected,
    conversationId,
    agentState,
    agentMode,
    voiceMode,
    lastLanguage,
    statusMessage,
    activeTaskId,
    activeGoal,
    activeModel,
    health,
    tools,
    messages,
    timeline,
    timelineOpen,
    isSubmitting,
    pendingPermission,
    auditOpen,
    auditEntries,
    memoryOpen,
    memoryNotes,
    workflows,
    settingsOpen,
    settings,
    voiceStatus,
    autoSpeak,
    isListening,
    isTranscribing,
    isSpeaking,
    lastSpokenText,
    setBackendConnected,
    setWsConnected,
    setAgentMode,
    setVoiceMode,
    setLastLanguage,
    setHealth,
    setTools,
    setSubmitting,
    setTimelineOpen,
    setActiveTaskId,
    setPendingPermission,
    setAuditOpen,
    setAuditEntries,
    setMemoryOpen,
    setMemoryNotes,
    setWorkflows,
    setSettingsOpen,
    setSettings,
    setVoiceStatus,
    setAutoSpeak,
    setListening,
    setTranscribing,
    setSpeaking,
    addUserMessage,
    addAssistantMessage,
    addErrorMessage,
    handleWSEvent
  } = useJarvisStore()

  const [permissionBusy, setPermissionBusy] = useState(false)
  const [auditLoading, setAuditLoading] = useState(false)
  const [memoryLoading, setMemoryLoading] = useState(false)
  const [settingsSaving, setSettingsSaving] = useState(false)
  const apiRef = useRef<JarvisApiClient | null>(null)
  const recorderRef = useRef<AudioRecorder>(new AudioRecorder())
  const loopRef = useRef<ContinuousVoiceLoop | null>(null)
  const playerRef = useRef<SpeechPlayer>(new SpeechPlayer())
  const lastSpokenIdRef = useRef<string | null>(null)
  const conversationTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const voiceModeRef = useRef(voiceMode)
  voiceModeRef.current = voiceMode
  const messagesEndRef = useRef<HTMLDivElement | null>(null)

  const isBusy = useMemo(
    () =>
      activeTaskId !== null ||
      isSpeaking ||
      agentState === 'Thinking' ||
      agentState === 'Planning' ||
      agentState === 'Executing' ||
      agentState === 'WaitingPermission',
    [activeTaskId, agentState, isSpeaking]
  )

  const refreshAudit = useCallback(async () => {
    const api = apiRef.current
    if (!api) return
    setAuditLoading(true)
    try {
      const entries = await api.getAuditLog(50)
      setAuditEntries(entries)
    } catch {
      // keep existing entries on transient error
    } finally {
      setAuditLoading(false)
    }
  }, [setAuditEntries])

  const refreshMemory = useCallback(async () => {
    const api = apiRef.current
    if (!api) return
    setMemoryLoading(true)
    try {
      const [notes, wfs] = await Promise.all([api.listMemoryNotes(), api.listWorkflows()])
      setMemoryNotes(notes)
      setWorkflows(wfs)
    } catch {
      // ignore transient error
    } finally {
      setMemoryLoading(false)
    }
  }, [setMemoryNotes, setWorkflows])

  useEffect(() => {
    let wsClient: JarvisWSClient | null = null
    let pollTimer: ReturnType<typeof setInterval> | null = null
    let cancelled = false

    const init = async () => {
      const cfg = (await window.jarvis?.getConfig()) ?? {
        backendUrl: DEFAULT_BACKEND_URL,
        wsUrl: DEFAULT_WS_URL
      }
      if (cancelled) return

      const api = new JarvisApiClient(cfg.backendUrl)
      apiRef.current = api

      const refreshHealth = async () => {
        try {
          const [healthRes, toolsRes, voiceRes, settingsRes] = await Promise.all([
            api.getHealth(),
            api.listTools(),
            api.getVoiceStatus().catch(() => null),
            api.getSettings().catch(() => null)
          ])
          if (cancelled) return
          setHealth(healthRes)
          setTools(toolsRes)
          setVoiceStatus(voiceRes)
          if (settingsRes && !useJarvisStore.getState().settings) {
            setSettings(settingsRes)
          }
        } catch {
          if (cancelled) return
          setBackendConnected(false)
          setHealth(null)
        }
      }

      await refreshHealth()
      pollTimer = setInterval(() => void refreshHealth(), 5000)

      wsClient = new JarvisWSClient({
        url: cfg.wsUrl,
        onEvent: handleWSEvent,
        onConnectionChange: setWsConnected
      })
      wsClient.connect()
    }

    void init()

    return () => {
      cancelled = true
      if (pollTimer) clearInterval(pollTimer)
      if (conversationTimerRef.current) clearTimeout(conversationTimerRef.current)
      wsClient?.disconnect()
      playerRef.current.stop()
      void recorderRef.current.cancel()
      void loopRef.current?.stop()
    }
  }, [
    handleWSEvent,
    setBackendConnected,
    setHealth,
    setSettings,
    setTools,
    setVoiceStatus,
    setWsConnected
  ])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // Pause hands-free loop while JARVIS is speaking to avoid self-triggering
  useEffect(() => {
    loopRef.current?.setPaused(isSpeaking)
  }, [isSpeaking])

  // Auto-speak new assistant messages in detected/preferred language
  useEffect(() => {
    if (!autoSpeak || !voiceStatus?.tts.available || !apiRef.current) return
    const latest = messages[messages.length - 1]
    if (!latest || latest.role !== 'assistant' || latest.id === lastSpokenIdRef.current) return
    lastSpokenIdRef.current = latest.id

    const api = apiRef.current
    const toSpeak = lastSpokenText || latest.content
    void api
      .synthesizeSpeech(toSpeak, lastLanguage)
      .then((audioBlob) => {
        playerRef.current.play(audioBlob, setSpeaking)
      })
      .catch(() => {
        setSpeaking(false)
      })
  }, [autoSpeak, lastLanguage, lastSpokenText, messages, setSpeaking, voiceStatus?.tts.available])

  const resetConversationTimeout = useCallback(() => {
    if (conversationTimerRef.current) clearTimeout(conversationTimerRef.current)
    const timeoutSec = settings?.conversation_timeout_seconds ?? 45
    conversationTimerRef.current = setTimeout(() => {
      if (voiceModeRef.current === 'conversation') {
        setVoiceMode('wake_word')
        const lang = useJarvisStore.getState().lastLanguage
        addAssistantMessage(
          lang === 'hinglish'
            ? 'Koi command nahi mila, standby mein ja raha hoon.'
            : 'No command heard, returning to standby.'
        )
      }
    }, timeoutSec * 1000)
  }, [addAssistantMessage, setVoiceMode, settings?.conversation_timeout_seconds])

  const handleSend = async (instruction: string, language = 'auto') => {
    const api = apiRef.current
    if (!api) return
    addUserMessage(instruction)
    setSubmitting(true)
    try {
      const resp = await api.submitCommand(instruction, agentMode, conversationId, language)
      setActiveTaskId(resp.task_id)
      if (voiceModeRef.current === 'conversation') resetConversationTimeout()
    } catch (err) {
      addErrorMessage(err instanceof Error ? err.message : 'Failed to submit command.')
    } finally {
      setSubmitting(false)
    }
  }

  const processTranscriptUtterance = useCallback(
    async (wavBlob: Blob, fromContinuousLoop: boolean) => {
      const api = apiRef.current
      if (!api) return
      setTranscribing(true)
      try {
        const res = await api.transcribeAudio(wavBlob)
        if (!res.speech_detected || !res.text.trim()) return

        const lang = res.language_tag || 'en'
        setLastLanguage(lang)

        // 1. Pre-LLM multilingual interruption (independent of Ollama)
        if (res.is_interruption) {
          playerRef.current.stop()
          setSpeaking(false)
          const reply = await api.interruptVoice(lang)
          addAssistantMessage(reply.reply)
          return
        }

        // 2. Wake-word mode: wait for "Hey JARVIS" / "JARVIS suno"
        if (fromContinuousLoop && voiceModeRef.current === 'wake_word') {
          if (!res.is_wake_word) return
          setVoiceMode('conversation')
          resetConversationTimeout()
          if (res.command_after_wake) {
            await handleSend(res.command_after_wake, lang)
          } else {
            addAssistantMessage(lang === 'hinglish' ? 'Haan, bataiye.' : "Yes, I'm listening.")
          }
          return
        }

        // 3. Exit phrase returns to lightweight wake-word standby
        if (res.is_exit_phrase) {
          if (conversationTimerRef.current) clearTimeout(conversationTimerRef.current)
          setVoiceMode(fromContinuousLoop ? 'wake_word' : 'manual')
          addAssistantMessage(
            lang === 'hinglish'
              ? 'Theek hai, standby mein ja raha hoon.'
              : 'Going back to standby.'
          )
          return
        }

        // 4. Active conversation / push-to-talk command (strip leading wake phrase if repeated)
        if (fromContinuousLoop) resetConversationTimeout()
        const cmd = res.is_wake_word && res.command_after_wake ? res.command_after_wake : res.text
        await handleSend(cmd.trim(), lang)
      } catch (err) {
        if (!fromContinuousLoop) {
          addErrorMessage(err instanceof Error ? err.message : 'Voice transcription failed.')
        }
      } finally {
        setTranscribing(false)
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [addAssistantMessage, addErrorMessage, resetConversationTimeout, setLastLanguage, setSpeaking, setTranscribing, setVoiceMode]
  )

  const handleStop = async () => {
    // Independent Emergency STOP: immediately halts audio, continuous loop, and active task
    playerRef.current.stop()
    setSpeaking(false)
    if (conversationTimerRef.current) clearTimeout(conversationTimerRef.current)
    if (isListening) {
      await recorderRef.current.cancel()
      setListening(false)
    }
    if (loopRef.current?.active) {
      await loopRef.current.stop()
      setVoiceMode('manual')
    }

    const api = apiRef.current
    if (!api || !activeTaskId) return
    try {
      await api.cancelTask(activeTaskId)
      setPendingPermission(null)
    } catch (err) {
      addErrorMessage(err instanceof Error ? err.message : 'Failed to cancel task.')
    }
  }

  const handleToggleWakeMode = async () => {
    if (voiceMode !== 'manual') {
      if (conversationTimerRef.current) clearTimeout(conversationTimerRef.current)
      await loopRef.current?.stop()
      loopRef.current = null
      setVoiceMode('manual')
      return
    }
    try {
      const loop = new ContinuousVoiceLoop({
        onUtterance: (wav) => {
          void processTranscriptUtterance(wav, true)
        },
        onError: (err) => {
          addErrorMessage(`Hands-free mic error: ${err.message}`)
          setVoiceMode('manual')
        }
      })
      await loop.start()
      loopRef.current = loop
      setVoiceMode('wake_word')
    } catch (err) {
      addErrorMessage(err instanceof Error ? err.message : 'Could not start wake-word mode.')
    }
  }

  const handleVoiceToggle = async () => {
    const api = apiRef.current
    if (!api) return

    playerRef.current.stop()
    setSpeaking(false)

    if (isListening) {
      setListening(false)
      const wavBlob = await recorderRef.current.stop()
      await processTranscriptUtterance(wavBlob, false)
      return
    }

    try {
      await recorderRef.current.start()
      setListening(true)
    } catch (err) {
      addErrorMessage(err instanceof Error ? err.message : 'Could not access microphone.')
      setListening(false)
    }
  }

  const handlePermissionDecision = async (approved: boolean, allowForTask: boolean) => {
    const api = apiRef.current
    if (!api || !pendingPermission) return
    setPermissionBusy(true)
    try {
      await api.submitPermissionDecision(pendingPermission.requestId, approved, allowForTask)
      setPendingPermission(null)
      if (auditOpen) void refreshAudit()
    } catch (err) {
      addErrorMessage(err instanceof Error ? err.message : 'Failed to submit permission decision.')
    } finally {
      setPermissionBusy(false)
    }
  }

  const handleToggleAudit = () => {
    const next = !auditOpen
    setAuditOpen(next)
    if (next) {
      setMemoryOpen(false)
      setSettingsOpen(false)
      void refreshAudit()
    }
  }

  const handleToggleMemory = () => {
    const next = !memoryOpen
    setMemoryOpen(next)
    if (next) {
      setAuditOpen(false)
      setSettingsOpen(false)
      void refreshMemory()
    }
  }

  const handleToggleSettings = async () => {
    const next = !settingsOpen
    setSettingsOpen(next)
    if (next) {
      setAuditOpen(false)
      setMemoryOpen(false)
      const api = apiRef.current
      if (api) {
        const s = await api.getSettings().catch(() => null)
        if (s) setSettings(s)
      }
    }
  }

  const handleSaveSettings = async (patch: Partial<JarvisSettings>) => {
    const api = apiRef.current
    if (!api) return
    setSettingsSaving(true)
    try {
      const updated = await api.updateSettings(patch)
      setSettings(updated)
      const vs = await api.getVoiceStatus().catch(() => null)
      if (vs) setVoiceStatus(vs)
      addAssistantMessage('Settings saved.')
    } catch (err) {
      addErrorMessage(err instanceof Error ? err.message : 'Failed to save settings.')
    } finally {
      setSettingsSaving(false)
    }
  }

  const handleAddMemoryNote = async (content: string, kind: string) => {
    const api = apiRef.current
    if (!api) return
    try {
      await api.createMemoryNote(content, kind)
      await refreshMemory()
    } catch (err) {
      addErrorMessage(err instanceof Error ? err.message : 'Failed to save memory note.')
    }
  }

  const handleDeleteMemoryNote = async (noteId: string) => {
    const api = apiRef.current
    if (!api) return
    try {
      await api.deleteMemoryNote(noteId)
      await refreshMemory()
    } catch (err) {
      addErrorMessage(err instanceof Error ? err.message : 'Failed to delete memory note.')
    }
  }

  const handleRunWorkflow = async (workflowId: string) => {
    const api = apiRef.current
    if (!api) return
    try {
      const resp = await api.runWorkflow(workflowId)
      setActiveTaskId(resp.task_id)
    } catch (err) {
      addErrorMessage(err instanceof Error ? err.message : 'Failed to run workflow.')
    }
  }

  const handleDeleteWorkflow = async (workflowId: string) => {
    const api = apiRef.current
    if (!api) return
    try {
      await api.deleteWorkflow(workflowId)
      await refreshMemory()
    } catch (err) {
      addErrorMessage(err instanceof Error ? err.message : 'Failed to delete workflow.')
    }
  }

  const ollamaOnline = Boolean(health?.ollama.reachable)
  const modelReady = Boolean(health?.ollama.model_available)

  return (
    <div className="flex h-screen w-screen flex-col bg-obsidian text-zinc-100">
      {/* Top Bar */}
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-charcoal px-5">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-md border border-amber-accent/40 bg-amber-accent/15 text-amber-soft">
            <Cpu className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-widest text-zinc-100">JARVIS</h1>
            <p className="text-[11px] text-zinc-500">Phase 7 · Multilingual Voice Agent</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void handleToggleWakeMode()}
            disabled={!backendConnected || !voiceStatus?.stt.available}
            title="Toggle Wake-Word / Continuous Conversation (Hey JARVIS / JARVIS suno)"
            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] transition-colors disabled:opacity-50 ${
              voiceMode === 'conversation'
                ? 'border-emerald-500/50 bg-emerald-500/15 text-emerald-300'
                : voiceMode === 'wake_word'
                  ? 'border-amber-accent/50 bg-amber-accent/15 text-amber-soft'
                  : 'border-border bg-surface text-zinc-300 hover:bg-obsidian'
            }`}
          >
            <Radio className={`h-3.5 w-3.5 ${voiceMode !== 'manual' ? 'animate-pulse' : ''}`} />
            {voiceMode === 'conversation'
              ? 'Live Conv'
              : voiceMode === 'wake_word'
                ? 'Wake Mode'
                : 'Hands-Free'}
          </button>

          <select
            value={agentMode}
            onChange={(e) => setAgentMode(e.target.value as AgentMode)}
            aria-label="Planner mode"
            className="rounded-md border border-border bg-obsidian px-2 py-1 text-[11px] text-zinc-200 focus:border-amber-accent/60 focus:outline-none"
          >
            <option value="default">Default</option>
            <option value="developer">Developer</option>
            <option value="research">Research</option>
          </select>

          <button
            type="button"
            onClick={handleToggleMemory}
            disabled={!backendConnected}
            className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] transition-colors disabled:opacity-50 ${
              memoryOpen
                ? 'border-amber-accent/50 bg-amber-accent/15 text-amber-soft'
                : 'border-border bg-surface text-zinc-300 hover:bg-obsidian'
            }`}
          >
            <Brain className="h-3.5 w-3.5" />
            Memory
          </button>

          <button
            type="button"
            onClick={() => void handleToggleSettings()}
            disabled={!backendConnected}
            aria-label="Open language and voice settings"
            className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] transition-colors disabled:opacity-50 ${
              settingsOpen
                ? 'border-amber-accent/50 bg-amber-accent/15 text-amber-soft'
                : 'border-border bg-surface text-zinc-300 hover:bg-obsidian'
            }`}
          >
            <Settings className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => {
              const next = !autoSpeak
              setAutoSpeak(next)
              if (!next) {
                playerRef.current.stop()
                setSpeaking(false)
              }
            }}
            title={
              voiceStatus
                ? `Auto-speak (${voiceStatus.tts.engine})`
                : 'Toggle spoken responses'
            }
            aria-label={autoSpeak ? 'Mute spoken responses' : 'Enable spoken responses'}
            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] transition-colors ${
              autoSpeak && voiceStatus?.tts.available
                ? 'border-amber-accent/40 bg-amber-accent/10 text-amber-soft'
                : 'border-border bg-surface text-zinc-400 hover:bg-obsidian'
            }`}
          >
            {autoSpeak ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
            {voiceStatus?.tts.available ? voiceStatus.tts.engine : 'TTS'}
          </button>

          <button
            type="button"
            onClick={handleToggleAudit}
            disabled={!backendConnected}
            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] transition-colors disabled:opacity-50 ${
              auditOpen
                ? 'border-amber-accent/50 bg-amber-accent/15 text-amber-soft'
                : 'border-border bg-surface text-zinc-300 hover:bg-obsidian'
            }`}
          >
            <History className="h-3.5 w-3.5" />
            Audit
          </button>
          <span
            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] ${
              backendConnected && wsConnected
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                : 'border-red-500/30 bg-red-500/10 text-red-300'
            }`}
          >
            {backendConnected && wsConnected ? (
              <Wifi className="h-3.5 w-3.5" />
            ) : (
              <WifiOff className="h-3.5 w-3.5" />
            )}
            {backendConnected ? (wsConnected ? 'Backend Live' : 'WS Reconnecting') : 'Backend Offline'}
          </span>

          <span
            title={health?.ollama.error ?? health?.ollama.active_model ?? 'Checking Ollama'}
            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] ${
              ollamaOnline && modelReady
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                : ollamaOnline
                  ? 'border-amber-accent/40 bg-amber-accent/10 text-amber-soft'
                  : 'border-zinc-700 bg-surface text-zinc-400'
            }`}
          >
            <PlugZap className="h-3.5 w-3.5" />
            {ollamaOnline
              ? modelReady
                ? health?.ollama.active_model
                : 'Model Missing'
              : 'Ollama Offline'}
          </span>

          <StatusPill state={agentState} />
        </div>
      </header>

      {/* Body */}
      <div className="flex min-h-0 flex-1">
        {/* Sidebar */}
        <aside className="hidden w-64 shrink-0 flex-col border-r border-border bg-charcoal/70 p-4 md:flex">
          <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">
            <Terminal className="h-3.5 w-3.5 text-amber-soft" />
            Registered Tools
          </div>

          <div className="space-y-2 overflow-y-auto pr-1">
            {tools.length === 0 ? (
              <p className="text-xs text-zinc-500">Waiting for backend tool catalog...</p>
            ) : (
              tools.map((tool) => (
                <div
                  key={tool.name}
                  className="rounded-md border border-border bg-obsidian/70 p-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-medium text-amber-soft">{tool.name}</span>
                    <span className="rounded bg-surface px-1.5 py-0.5 text-[10px] uppercase text-zinc-400">
                      {tool.permission_tier}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] leading-snug text-zinc-400">{tool.description}</p>
                </div>
              ))
            )}
          </div>

          <div className="mt-auto rounded-md border border-border bg-obsidian/60 p-3 text-[11px] text-zinc-400">
            <div className="mb-1 flex items-center gap-1.5 font-medium text-zinc-300">
              <ShieldCheck className="h-3.5 w-3.5 text-amber-soft" />
              Safety Active
            </div>
            <p className="leading-relaxed">
              Localhost only (`127.0.0.1`). No arbitrary shell execution. All actions go through
              schema-validated tools.
            </p>
          </div>
        </aside>

        {/* Main Panel */}
        <main className="flex min-w-0 flex-1 flex-col">
          {/* Ollama Offline Banner */}
          {backendConnected && health && (!health.ollama.reachable || !health.ollama.model_available) && (
            <div className="border-b border-amber-accent/30 bg-amber-accent/10 px-5 py-2.5 text-xs text-amber-soft">
              {!health.ollama.reachable ? (
                <>
                  <strong>Ollama is not running.</strong> Install it with{' '}
                  <code className="rounded bg-obsidian px-1.5 py-0.5 font-mono text-zinc-200">
                    winget install Ollama.Ollama
                  </code>{' '}
                  then run{' '}
                  <code className="rounded bg-obsidian px-1.5 py-0.5 font-mono text-zinc-200">
                    ollama pull {health.ollama.configured_model}
                  </code>
                  .
                </>
              ) : (
                <>
                  <strong>Model not found.</strong> Run{' '}
                  <code className="rounded bg-obsidian px-1.5 py-0.5 font-mono text-zinc-200">
                    ollama pull {health.ollama.configured_model}
                  </code>{' '}
                  to enable planning.
                </>
              )}
            </div>
          )}

          {/* Chat Messages */}
          <div className="flex-1 overflow-y-auto px-6 py-5">
            {messages.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center text-center">
                <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl border border-amber-accent/30 bg-amber-accent/10 text-amber-soft">
                  <Cpu className="h-6 w-6" />
                </div>
                <h2 className="text-base font-medium text-zinc-200">JARVIS Ready</h2>
                <p className="mt-1 max-w-md text-sm text-zinc-400">
                  Type an instruction below to test the local planning and tool execution pipeline,
                  such as <span className="font-mono text-amber-soft">&quot;open notepad&quot;</span>.
                </p>
              </div>
            ) : (
              <div className="mx-auto max-w-3xl space-y-4">
                {messages.map((entry) => (
                  <ChatMessage key={entry.id} entry={entry} />
                ))}
                <div ref={messagesEndRef} />
              </div>
            )}
          </div>

          {/* Collapsible Task Timeline */}
          <TaskTimeline
            goal={activeGoal}
            model={activeModel}
            steps={timeline}
            open={timelineOpen}
            onToggle={() => setTimelineOpen(!timelineOpen)}
          />

          {/* Bottom Bar */}
          <footer className="flex shrink-0 items-center gap-3 border-t border-border bg-charcoal px-5 py-3">
            <VoiceButton
              listening={isListening}
              transcribing={isTranscribing}
              disabled={!backendConnected || isSubmitting || !voiceStatus?.stt.available}
              onToggle={() => void handleVoiceToggle()}
            />
            <ChatInput
              disabled={!backendConnected || isSubmitting || activeTaskId !== null || isListening}
              placeholder={
                !backendConnected
                  ? 'Waiting for JARVIS backend...'
                  : isListening
                    ? 'Listening... click mic to stop and send'
                    : isTranscribing
                      ? 'Transcribing speech...'
                      : activeTaskId !== null
                        ? statusMessage || 'Executing task...'
                        : 'Give JARVIS a command (type or click mic)...'
              }
              onSubmit={(text) => void handleSend(text)}
            />
            <EmergencyStopButton
              active={isBusy || isListening || voiceMode !== 'manual'}
              onStop={() => void handleStop()}
            />
          </footer>
        </main>

        {/* Audit Log Drawer */}
        <AuditLogViewer
          open={auditOpen}
          entries={auditEntries}
          loading={auditLoading}
          onRefresh={() => void refreshAudit()}
          onClose={() => setAuditOpen(false)}
        />

        {/* Memory & Workflows Drawer */}
        <MemoryPanel
          open={memoryOpen}
          notes={memoryNotes}
          workflows={workflows}
          loading={memoryLoading}
          onAddNote={(content, kind) => void handleAddMemoryNote(content, kind)}
          onDeleteNote={(id) => void handleDeleteMemoryNote(id)}
          onRunWorkflow={(id) => void handleRunWorkflow(id)}
          onDeleteWorkflow={(id) => void handleDeleteWorkflow(id)}
          onRefresh={() => void refreshMemory()}
          onClose={() => setMemoryOpen(false)}
        />

        {/* Language & Voice Settings Drawer */}
        <SettingsPanel
          open={settingsOpen}
          settings={settings}
          saving={settingsSaving}
          onSave={(patch) => void handleSaveSettings(patch)}
          onClose={() => setSettingsOpen(false)}
        />
      </div>

      {/* Blocking Permission Approval Dialog */}
      <ApprovalDialog
        request={pendingPermission}
        busy={permissionBusy}
        onDecide={(approved, allowForTask) => void handlePermissionDecision(approved, allowForTask)}
      />
    </div>
  )
}
