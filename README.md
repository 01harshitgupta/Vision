# JARVIS — Personal AI Computer Agent

A local-first, privacy-preserving personal AI computer agent for Windows 10/11 (x64). Runs exclusively on free and open-source tools with strict user permissions, structured tool execution, and no paid APIs or cloud dependencies.

> **Current Status:** Phase 5 — Memory & Advanced Agent (Phases 1–5 implemented, tested, and pushed; Phase 6 packaging/hardening next)

## Architecture

- **Desktop Shell:** Electron + React 18 + TypeScript (`electron-vite`, Tailwind CSS, Zustand, Zod)
- **Backend:** Python 3.12 + FastAPI + WebSocket (`127.0.0.1:8765`, **25 schema-validated tools**)
- **Local LLM:** Ollama (`http://127.0.0.1:11434`, default model `qwen2.5:3b-instruct`, modes: `default` / `developer` / `research`)
- **Voice (offline, CPU-friendly):** `faster-whisper` (`int8` lazy-loaded STT), pure-NumPy RMS VAD, `piper-tts` ONNX TTS (auto-falls back to Windows offline SAPI5 when no `.onnx` voice is in `resources/voices/`), optional wakeword stub (`WAKEWORD_ENABLED=false`)
- **Automation, Files & Browser:** `pywinauto` (UIA), `pyautogui` (`FAILSAFE = True`), `Pillow`, `psutil`, `PathGuard`, `pypdf`, `send2trash` (Recycle Bin), Playwright Chromium (`http`/`https` only, no CAPTCHA/auth bypass)
- **Memory & Safety:** SQLite with numbered SQL migrations (`conversations`, `messages`, `tasks`, `task_steps`, `preferences`, `workflows`, `memory_notes`, `audit_log`), allowlisted `CommandAllowlist` (`shell=False`), tiered `PermissionManager` + blocking `ApprovalDialog`, post-action `ActionVerifier`, Emergency STOP

> **Optional browser binary (for live Playwright browsing):**
> ```powershell
> .\backend\.venv\Scripts\playwright.exe install chromium
> ```

## Prerequisites (Windows 10/11 x64)

1. **Node.js LTS (20+)** and **npm**
2. **Python 3.12** (recommended for ML/Windows automation wheel compatibility)
3. **Ollama** (optional during UI/backend testing; required for live NL planning):
   ```powershell
   winget install Ollama.Ollama
   ollama pull qwen2.5:3b-instruct
   ```

## Quick Start (Development)

### 1. Backend Setup
```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
cd ..
```

### 2. Frontend Setup
```powershell
npm install
```
> **Note (Node 26 / npm 11):** npm 11 may skip postinstall scripts for `electron` and `esbuild`. If `node_modules\electron\dist\electron.exe` is missing, approve scripts (`npm install-scripts approve electron esbuild`) or extract the cached zip in `%LOCALAPPDATA%\electron\Cache` into `node_modules\electron\dist` and write `electron.exe` to `node_modules\electron\path.txt`.

### 3. Environment Configuration
Copy `.env.example` to `.env` if you want to customize host, port, or Ollama model:
```powershell
Copy-Item .env.example .env
```

### 4. Run Both (Electron spawns backend automatically)
```powershell
npm run dev
```

Or run the backend separately:
```powershell
.\scripts\dev.bat
```
Or backend alone:
```powershell
cd backend
.\.venv\Scripts\python.exe main.py
```

## Running Tests & Checks

### Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

### Frontend
```powershell
npm run typecheck
npm test
npm run build
```

## Repository
- Remote: `https://github.com/01harshitgupta/Vision.git`
- Roadmap & progress tracker: [DEVELOPMENT.md](./DEVELOPMENT.md)

## Safety Guarantees
- Backend binds strictly to `127.0.0.1`.
- No arbitrary execution of LLM-generated shell commands.
- All actions pass through typed, schema-validated tools.
- Emergency STOP cancels active tasks cleanly.
