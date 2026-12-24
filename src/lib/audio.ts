/**
 * Zero-dependency Web Audio API helpers:
 * - AudioRecorder: captures microphone into 16 kHz mono 16-bit PCM WAV (Whisper-ready)
 * - SpeechPlayer: plays WAV blobs with instant interrupt/stop
 */

const TARGET_SAMPLE_RATE = 16000

function downsampleBuffer(
  buffer: Float32Array,
  inputSampleRate: number,
  targetSampleRate: number
): Float32Array {
  if (inputSampleRate === targetSampleRate) return buffer
  const ratio = inputSampleRate / targetSampleRate
  const newLength = Math.max(1, Math.round(buffer.length / ratio))
  const result = new Float32Array(newLength)
  for (let i = 0; i < newLength; i++) {
    const start = Math.floor(i * ratio)
    const end = Math.min(buffer.length, Math.floor((i + 1) * ratio))
    let sum = 0
    let count = 0
    for (let j = start; j < end; j++) {
      sum += buffer[j]
      count++
    }
    result[i] = count > 0 ? sum / count : 0
  }
  return result
}

function writeAscii(view: DataView, offset: number, value: string): void {
  for (let i = 0; i < value.length; i++) {
    view.setUint8(offset + i, value.charCodeAt(i))
  }
}

export function encodePcm16Wav(samples: Float32Array, sampleRate: number): Blob {
  const dataLength = samples.length * 2
  const buffer = new ArrayBuffer(44 + dataLength)
  const view = new DataView(buffer)

  writeAscii(view, 0, 'RIFF')
  view.setUint32(4, 36 + dataLength, true)
  writeAscii(view, 8, 'WAVE')
  writeAscii(view, 12, 'fmt ')
  view.setUint32(16, 16, true) // PCM header size
  view.setUint16(20, 1, true) // PCM format
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * 2, true) // byte rate
  view.setUint16(32, 2, true) // block align
  view.setUint16(34, 16, true) // bits per sample
  writeAscii(view, 36, 'data')
  view.setUint32(40, dataLength, true)

  let offset = 44
  for (let i = 0; i < samples.length; i++, offset += 2) {
    const s = Math.max(-1, Math.min(1, samples[i]))
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true)
  }
  return new Blob([buffer], { type: 'audio/wav' })
}

export class AudioRecorder {
  private stream: MediaStream | null = null
  private context: AudioContext | null = null
  private processor: ScriptProcessorNode | null = null
  private chunks: Float32Array[] = []
  private inputSampleRate = 48000

  async start(): Promise<void> {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error('Microphone capture is not available in this environment.')
    }
    this.chunks = []
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    this.context = new AudioContext()
    this.inputSampleRate = this.context.sampleRate

    const source = this.context.createMediaStreamSource(this.stream)
    // ScriptProcessorNode works reliably across Electron versions without AudioWorklet bundling
    this.processor = this.context.createScriptProcessor(4096, 1, 1)
    this.processor.onaudioprocess = (event) => {
      const channel = event.inputBuffer.getChannelData(0)
      this.chunks.push(new Float32Array(channel))
    }
    source.connect(this.processor)
    this.processor.connect(this.context.destination)
  }

  async stop(): Promise<Blob> {
    const totalLen = this.chunks.reduce((acc, c) => acc + c.length, 0)
    const merged = new Float32Array(totalLen)
    let offset = 0
    for (const chunk of this.chunks) {
      merged.set(chunk, offset)
      offset += chunk.length
    }
    const inputRate = this.inputSampleRate
    await this.cleanup()

    const downsampled = downsampleBuffer(merged, inputRate, TARGET_SAMPLE_RATE)
    return encodePcm16Wav(downsampled, TARGET_SAMPLE_RATE)
  }

  async cancel(): Promise<void> {
    await this.cleanup()
  }

  private async cleanup(): Promise<void> {
    this.chunks = []
    if (this.processor) {
      this.processor.disconnect()
      this.processor.onaudioprocess = null
      this.processor = null
    }
    if (this.stream) {
      for (const track of this.stream.getTracks()) track.stop()
      this.stream = null
    }
    if (this.context) {
      await this.context.close()
      this.context = null
    }
  }
}

export class SpeechPlayer {
  private audio: HTMLAudioElement | null = null
  private objectUrl: string | null = null

  play(wavBlob: Blob, onStateChange?: (playing: boolean) => void): void {
    this.stop()
    const url = URL.createObjectURL(wavBlob)
    const audio = new Audio(url)
    this.audio = audio
    this.objectUrl = url

    onStateChange?.(true)
    const finalize = () => {
      if (this.audio === audio) {
        this.cleanupUrl()
        this.audio = null
        onStateChange?.(false)
      }
    }
    audio.onended = finalize
    audio.onerror = finalize
    void audio.play().catch(finalize)
  }

  stop(): void {
    if (this.audio) {
      this.audio.pause()
      this.audio.currentTime = 0
      this.audio.onended = null
      this.audio.onerror = null
      this.audio = null
    }
    this.cleanupUrl()
  }

  private cleanupUrl(): void {
    if (this.objectUrl) {
      URL.revokeObjectURL(this.objectUrl)
      this.objectUrl = null
    }
  }
}

export interface ContinuousVoiceOptions {
  rmsThreshold?: number
  silenceMs?: number
  minUtteranceMs?: number
  onUtterance: (wavBlob: Blob) => void
  onError?: (err: Error) => void
}

/**
 * Lightweight local RMS-gated utterance detector for Wake-Word and Continuous modes.
 * Never sends idle silence audio to the backend or LLM.
 */
export class ContinuousVoiceLoop {
  private stream: MediaStream | null = null
  private context: AudioContext | null = null
  private processor: ScriptProcessorNode | null = null
  private buffer: Float32Array[] = []
  private speaking = false
  private silenceStart = 0
  private speechStart = 0
  private paused = false
  private running = false
  private inputSampleRate = 48000

  private readonly rmsThreshold: number
  private readonly silenceMs: number
  private readonly minUtteranceMs: number
  private readonly onUtterance: (wavBlob: Blob) => void
  private readonly onError?: (err: Error) => void

  constructor(opts: ContinuousVoiceOptions) {
    this.rmsThreshold = opts.rmsThreshold ?? 0.022
    this.silenceMs = opts.silenceMs ?? 1100
    this.minUtteranceMs = opts.minUtteranceMs ?? 300
    this.onUtterance = opts.onUtterance
    this.onError = opts.onError
  }

  get active(): boolean {
    return this.running
  }

  setPaused(paused: boolean): void {
    this.paused = paused
    if (paused) {
      this.speaking = false
      this.buffer = []
    }
  }

  async start(): Promise<void> {
    if (this.running) return
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error('Microphone capture is not available in this environment.')
    }
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      this.context = new AudioContext()
      this.inputSampleRate = this.context.sampleRate
      const source = this.context.createMediaStreamSource(this.stream)
      this.processor = this.context.createScriptProcessor(4096, 1, 1)
      this.running = true

      this.processor.onaudioprocess = (event) => {
        if (!this.running || this.paused) return
        const chunk = new Float32Array(event.inputBuffer.getChannelData(0))
        let sumSq = 0
        for (let i = 0; i < chunk.length; i++) sumSq += chunk[i] * chunk[i]
        const rms = Math.sqrt(sumSq / chunk.length)
        const now = Date.now()

        if (rms >= this.rmsThreshold) {
          if (!this.speaking) {
            this.speaking = true
            this.speechStart = now
            this.buffer = []
          }
          this.silenceStart = 0
          this.buffer.push(chunk)
        } else if (this.speaking) {
          this.buffer.push(chunk)
          if (this.silenceStart === 0) {
            this.silenceStart = now
          } else if (now - this.silenceStart >= this.silenceMs) {
            const durationMs = now - this.speechStart
            const chunks = this.buffer
            this.buffer = []
            this.speaking = false
            this.silenceStart = 0
            if (durationMs >= this.minUtteranceMs) {
              this.emitUtterance(chunks)
            }
          }
        }
      }

      source.connect(this.processor)
      this.processor.connect(this.context.destination)
    } catch (err) {
      await this.stop()
      const error = err instanceof Error ? err : new Error(String(err))
      this.onError?.(error)
      throw error
    }
  }

  private emitUtterance(chunks: Float32Array[]): void {
    const total = chunks.reduce((acc, c) => acc + c.length, 0)
    const merged = new Float32Array(total)
    let offset = 0
    for (const c of chunks) {
      merged.set(c, offset)
      offset += c.length
    }
    const downsampled = downsampleBuffer(merged, this.inputSampleRate, TARGET_SAMPLE_RATE)
    this.onUtterance(encodePcm16Wav(downsampled, TARGET_SAMPLE_RATE))
  }

  async stop(): Promise<void> {
    this.running = false
    this.speaking = false
    this.buffer = []
    if (this.processor) {
      this.processor.disconnect()
      this.processor.onaudioprocess = null
      this.processor = null
    }
    if (this.stream) {
      for (const track of this.stream.getTracks()) track.stop()
      this.stream = null
    }
    if (this.context) {
      await this.context.close()
      this.context = null
    }
  }
}
