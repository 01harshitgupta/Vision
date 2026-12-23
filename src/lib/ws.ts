import { WSEventSchema, type WSEvent } from '@/types/protocol'

export interface JarvisWSOptions {
  url: string
  onEvent: (event: WSEvent) => void
  onConnectionChange: (connected: boolean) => void
}

export class JarvisWSClient {
  private ws: WebSocket | null = null
  private closedByCaller = false
  private reconnectDelay = 500
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null
  private pingTimer: ReturnType<typeof setInterval> | null = null

  constructor(private readonly opts: JarvisWSOptions) {}

  connect(): void {
    this.closedByCaller = false
    this.openSocket()
  }

  disconnect(): void {
    this.closedByCaller = true
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer)
      this.reconnectTimer = null
    }
    this.clearPing()
    if (this.ws) {
      this.ws.close()
      this.ws = null
    }
    this.opts.onConnectionChange(false)
  }

  private openSocket(): void {
    try {
      const socket = new WebSocket(this.opts.url)
      this.ws = socket

      socket.onopen = () => {
        this.reconnectDelay = 500
        this.opts.onConnectionChange(true)
        this.startPing()
      }

      socket.onmessage = (evt) => {
        try {
          const parsed = JSON.parse(String(evt.data))
          const validated = WSEventSchema.safeParse(parsed)
          if (validated.success && validated.data.type !== 'pong') {
            this.opts.onEvent(validated.data)
          }
        } catch {
          // ignore malformed frames
        }
      }

      socket.onclose = () => {
        this.clearPing()
        this.opts.onConnectionChange(false)
        this.ws = null
        if (!this.closedByCaller) {
          this.scheduleReconnect()
        }
      }

      socket.onerror = () => {
        socket.close()
      }
    } catch {
      this.opts.onConnectionChange(false)
      if (!this.closedByCaller) {
        this.scheduleReconnect()
      }
    }
  }

  private startPing(): void {
    this.clearPing()
    this.pingTimer = setInterval(() => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: 'ping' }))
      }
    }, 20000)
  }

  private clearPing(): void {
    if (this.pingTimer) {
      clearInterval(this.pingTimer)
      this.pingTimer = null
    }
  }

  private scheduleReconnect(): void {
    if (this.reconnectTimer) return
    const delay = this.reconnectDelay
    this.reconnectDelay = Math.min(this.reconnectDelay * 2, 5000)
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null
      this.openSocket()
    }, delay)
  }
}
