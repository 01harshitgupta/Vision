import React, { useEffect, useState } from 'react'
import { Globe, Save, Settings, X } from 'lucide-react'
import type { JarvisSettings } from '@/types/protocol'

interface SettingsPanelProps {
  open: boolean
  settings: JarvisSettings | null
  saving?: boolean
  onSave: (patch: Partial<JarvisSettings>) => void
  onClose: () => void
}

export function SettingsPanel({
  open,
  settings,
  saving = false,
  onSave,
  onClose
}: SettingsPanelProps): React.JSX.Element | null {
  const [sttMode, setSttMode] = useState<'auto' | 'en' | 'hi' | 'hinglish'>('auto')
  const [replyLang, setReplyLang] = useState<'auto' | 'hi' | 'en'>('auto')
  const [whisperModel, setWhisperModel] = useState('base')
  const [onlineTts, setOnlineTts] = useState(false)
  const [timeoutSec, setTimeoutSec] = useState(45)
  const [wakeText, setWakeText] = useState('hey jarvis, jarvis suno')

  useEffect(() => {
    if (!settings) return
    setSttMode(settings.stt_language_mode)
    setReplyLang(settings.response_language)
    setWhisperModel(settings.whisper_model)
    setOnlineTts(settings.online_tts_enabled)
    setTimeoutSec(settings.conversation_timeout_seconds)
    setWakeText(settings.wake_phrases.join(', '))
  }, [settings])

  if (!open) return null

  const handleSave = () => {
    const wakePhrases = wakeText
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
    onSave({
      stt_language_mode: sttMode,
      response_language: replyLang,
      whisper_model: whisperModel,
      online_tts_enabled: onlineTts,
      conversation_timeout_seconds: Math.max(10, Math.min(300, Number(timeoutSec) || 45)),
      wake_phrases: wakePhrases.length > 0 ? wakePhrases : ['hey jarvis', 'jarvis suno']
    })
  }

  return (
    <aside
      aria-label="Language and voice settings"
      className="flex w-80 shrink-0 flex-col border-l border-border bg-charcoal"
    >
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-300">
          <Settings className="h-3.5 w-3.5 text-amber-soft" />
          Language &amp; Voice
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close settings panel"
          className="rounded p-1 text-zinc-400 hover:bg-surface hover:text-zinc-200"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
        <div>
          <label className="mb-1 block text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
            Speech Recognition Language
          </label>
          <select
            value={sttMode}
            onChange={(e) => setSttMode(e.target.value as 'auto' | 'en' | 'hi' | 'hinglish')}
            aria-label="Speech recognition language"
            className="w-full rounded-md border border-border bg-obsidian px-2.5 py-1.5 text-zinc-200"
          >
            <option value="auto">Automatic Detection (Default)</option>
            <option value="hinglish">Hinglish-Friendly Auto</option>
            <option value="hi">Hindi (हिन्दी)</option>
            <option value="en">English</option>
          </select>
        </div>

        <div>
          <label className="mb-1 block text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
            Voice Response Language
          </label>
          <select
            value={replyLang}
            onChange={(e) => setReplyLang(e.target.value as 'auto' | 'hi' | 'en')}
            aria-label="Voice response language"
            className="w-full rounded-md border border-border bg-obsidian px-2.5 py-1.5 text-zinc-200"
          >
            <option value="auto">Match User&apos;s Current Language</option>
            <option value="hi">Always Reply in Hindi</option>
            <option value="en">Always Reply in English</option>
          </select>
        </div>

        <div>
          <label className="mb-1 block text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
            Whisper Model (CPU int8)
          </label>
          <select
            value={whisperModel}
            onChange={(e) => setWhisperModel(e.target.value)}
            aria-label="Whisper model"
            className="w-full rounded-md border border-border bg-obsidian px-2.5 py-1.5 text-zinc-200"
          >
            <option value="base">base (fast, already cached)</option>
            <option value="small">small (better Hinglish accuracy)</option>
          </select>
        </div>

        <div>
          <label className="mb-1 block text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
            Wake Phrases (comma-separated)
          </label>
          <input
            type="text"
            value={wakeText}
            onChange={(e) => setWakeText(e.target.value)}
            aria-label="Wake phrases"
            className="w-full rounded-md border border-border bg-obsidian px-2.5 py-1.5 text-zinc-200"
          />
        </div>

        <div>
          <label className="mb-1 block text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
            Conversation Inactivity Timeout (sec)
          </label>
          <input
            type="number"
            min={10}
            max={300}
            value={timeoutSec}
            onChange={(e) => setTimeoutSec(Number(e.target.value))}
            aria-label="Conversation timeout"
            className="w-full rounded-md border border-border bg-obsidian px-2.5 py-1.5 text-zinc-200"
          />
        </div>

        <div className="rounded-md border border-border bg-obsidian/70 p-3">
          <label className="flex cursor-pointer items-start gap-2.5">
            <input
              type="checkbox"
              checked={onlineTts}
              onChange={(e) => setOnlineTts(e.target.checked)}
              aria-label="Enable optional online edge-tts"
              className="mt-0.5 accent-amber-accent"
            />
            <span>
              <span className="flex items-center gap-1 font-medium text-zinc-200">
                <Globe className="h-3.5 w-3.5 text-amber-soft" />
                Optional Online Neural TTS (edge-tts)
              </span>
              <span className="mt-0.5 block text-[11px] leading-snug text-zinc-400">
                Requires internet. Sends reply text to Microsoft neural voice for natural
                Hindi/Hinglish speech when no Piper Hindi `.onnx` model is installed. Off by default.
              </span>
            </span>
          </label>
        </div>
      </div>

      <div className="border-t border-border p-3">
        <button
          type="button"
          onClick={handleSave}
          disabled={saving}
          className="inline-flex w-full items-center justify-center gap-1.5 rounded-md border border-amber-accent/50 bg-amber-accent/15 px-3 py-2 text-xs font-semibold text-amber-soft hover:bg-amber-accent/25 disabled:opacity-50"
        >
          <Save className="h-3.5 w-3.5" />
          {saving ? 'Saving...' : 'Save Settings'}
        </button>
      </div>
    </aside>
  )
}
