import { app, BrowserWindow, ipcMain, shell } from 'electron'
import { spawn, type ChildProcess } from 'child_process'
import { existsSync } from 'fs'
import { join } from 'path'

const BACKEND_HOST = process.env.JARVIS_HOST || '127.0.0.1'
const BACKEND_PORT = Number(process.env.JARVIS_PORT || '8765')
const BACKEND_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}`
const BACKEND_WS_URL = `ws://${BACKEND_HOST}:${BACKEND_PORT}/ws`

let mainWindow: BrowserWindow | null = null
let backendProcess: ChildProcess | null = null
let backendOwnedByUs = false

function resolveBackendPaths(): { pythonExe: string; cwd: string; script: string } {
  const projectRoot = app.isPackaged ? process.resourcesPath : app.getAppPath()
  const backendDir = join(projectRoot, 'backend')
  const venvPython = join(backendDir, '.venv', 'Scripts', 'python.exe')
  const pythonExe = existsSync(venvPython) ? venvPython : 'python'
  return {
    pythonExe,
    cwd: backendDir,
    script: join(backendDir, 'main.py')
  }
}

async function isBackendAlive(): Promise<boolean> {
  try {
    const res = await fetch(`${BACKEND_URL}/health`, { signal: AbortSignal.timeout(1000) })
    return res.ok
  } catch {
    return false
  }
}

async function ensureBackendRunning(): Promise<void> {
  if (await isBackendAlive()) {
    backendOwnedByUs = false
    console.log('[JARVIS] Connected to existing backend at', BACKEND_URL)
    return
  }

  const { pythonExe, cwd, script } = resolveBackendPaths()
  if (!existsSync(script)) {
    console.error('[JARVIS] Backend entry not found at', script)
    return
  }

  console.log('[JARVIS] Starting backend:', pythonExe, script)
  backendProcess = spawn(pythonExe, [script], {
    cwd,
    env: {
      ...process.env,
      JARVIS_HOST: BACKEND_HOST,
      JARVIS_PORT: String(BACKEND_PORT),
      PYTHONUNBUFFERED: '1'
    },
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: true
  })
  backendOwnedByUs = true

  backendProcess.stdout?.on('data', (chunk) => {
    process.stdout.write(`[backend] ${chunk.toString()}`)
  })
  backendProcess.stderr?.on('data', (chunk) => {
    process.stderr.write(`[backend] ${chunk.toString()}`)
  })
  backendProcess.on('exit', (code, signal) => {
    console.log(`[JARVIS] Backend exited (code=${code}, signal=${signal})`)
    backendProcess = null
  })
}

function stopBackend(): void {
  if (backendProcess && backendOwnedByUs) {
    try {
      const pid = backendProcess.pid
      if (process.platform === 'win32' && pid) {
        // Kill the full process tree so venv wrapper + child Python process both exit cleanly
        spawn('taskkill', ['/pid', String(pid), '/T', '/F'], {
          stdio: 'ignore',
          windowsHide: true
        })
      } else {
        backendProcess.kill()
      }
    } catch (err) {
      console.error('[JARVIS] Failed to stop backend:', err)
    }
    backendProcess = null
    backendOwnedByUs = false
  }
}

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: 1220,
    height: 780,
    minWidth: 900,
    minHeight: 600,
    backgroundColor: '#0f1115',
    title: 'JARVIS',
    autoHideMenuBar: true,
    webPreferences: {
      preload: join(__dirname, '../preload/preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true
    }
  })

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('https://') || url.startsWith('http://')) {
      void shell.openExternal(url)
    }
    return { action: 'deny' }
  })

  mainWindow.webContents.on('will-navigate', (event, url) => {
    const devUrl = process.env.ELECTRON_RENDERER_URL
    if (devUrl && url.startsWith(devUrl)) return
    event.preventDefault()
  })

  if (!app.isPackaged && process.env.ELECTRON_RENDERER_URL) {
    void mainWindow.loadURL(process.env.ELECTRON_RENDERER_URL)
  } else {
    void mainWindow.loadFile(join(__dirname, '../renderer/index.html'))
  }

  mainWindow.on('closed', () => {
    mainWindow = null
  })
}

ipcMain.handle('jarvis:get-config', () => ({
  backendUrl: BACKEND_URL,
  wsUrl: BACKEND_WS_URL
}))

app.whenReady().then(async () => {
  await ensureBackendRunning()
  createWindow()

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow()
    }
  })
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    stopBackend()
    app.quit()
  }
})

app.on('before-quit', () => {
  stopBackend()
})
