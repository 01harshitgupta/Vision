# DEVELOPMENT.md — JARVIS Progress Tracker

## Repository & Environment
- **Git remote:** `https://github.com/01harshitgupta/Vision.git` (`main`)
- **Host OS:** Windows 11 Home Single Language (x64, build 26300)
- **CPU / RAM:** Intel Core Ultra 5 225H (14 cores) / 15.2 GB RAM
- **Node / npm:** v26.14.0 / 11.21.3
- **Python (backend venv):** 3.12.10 (`py -3.12 -m venv backend\.venv`)
- **Ollama:** Installed & live at `http://127.0.0.1:11434` (`model_available=True` verified during Phase 2 smoke test)

---

## Phases

### Phase 1 — Foundation (`completed`)
- [x] Workspace and environment inspection
- [x] Architecture & dependency plan approved
- [x] Git repository initialized with `origin`
- [x] Backend FastAPI scaffold + `/health`
- [x] Ollama async client + model availability check
- [x] Declarative tool registry + `echo` + `launch_app` (Windows discovery, `shell=False`)
- [x] Structured single-step planner (Pydantic `TaskPlan` + retry on invalid JSON)
- [x] Task orchestrator + state machine + cancel (Emergency STOP)
- [x] REST routes (`/commands`, `/tasks/{id}`, `/tasks/{id}/cancel`, `/tools`) + WebSocket `/ws`
- [x] Electron main/preload (spawns/stops Python backend, strict `contextIsolation`)
- [x] React + TS UI (dark charcoal + amber, `StatusPill`, chat view, collapsible `TaskTimeline`, `EmergencyStopButton`, live health pill)
- [x] Unit/integration tests (`pytest`, `vitest`) + lint + typecheck + production build
- [x] Live backend smoke test (`/health`, `/tools`, Windows app discovery = 68 apps)
- [x] Committed & pushed to `origin/main` (`0f86fab`)

### Phase 2 — Desktop Automation (`completed` — interactive GUI check pending user session)
- [x] Backend deps installed: `pywinauto`, `pyautogui`, `Pillow`, `psutil`
- [x] Tiered `PermissionManager` (`read` auto, `write`/`destructive`/`network`/`terminal` gated over WS + REST, 120s deny-by-default, `allow_for_task` for `write` only, Emergency STOP cancels pending)
- [x] SQLite `AuditLog` (`backend/security/audit_log.py`) with secret/token/sensitive masking & screenshot data omission + `GET /audit`
- [x] `ActionVerifier` (`backend/agent/verifier.py`) checking PIDs, foreground window title, close counts, screenshot bytes, UI elements
- [x] Desktop tools registered (9 total): `echo`, `launch_app`, `focus_window`, `read_ui`, `screenshot`, `close_app`, `type_text`, `press_keys`, `click`
- [x] Multi-step planner prompt updated (`requires_permission: true` for non-read tools)
- [x] REST routes `POST /permissions/{request_id}/decision` and `GET /audit`
- [x] Frontend `ApprovalDialog`, `AuditLogViewer` drawer, inline screenshot preview in `TaskTimeline`
- [x] Fixed `read_ui` bug caught by live Windows check (`Desktop.get_active()` does not exist in pywinauto UIA; replaced with `GetForegroundWindow()` + `desktop.window(handle=hwnd).wrapper_object()`)

#### Phase 2 Verification Checklist
- [x] `ruff check .` passes — All checks passed
- [x] `pytest` passes — 22/22 passed
- [x] `npm run typecheck` passes
- [x] `npm test` passes — 6/6 passed
- [x] `npm run build` succeeds
- [x] Live backend smoke test confirms `/health` (`ollama.reachable=True`, `model_available=True`), `/tools` (9 tools with tiers), and `/audit`
- [x] Live Ollama planning verified with `qwen2.5:3b-instruct`: `"open notepad"` → valid single-step `launch_app(app_name="notepad")` plan (`requires_permission=False`)
- [x] Pillow `1920x1080` → `1280x720` JPEG pipeline verified (`5686 bytes`)
- [x] Committed & pushed to `origin/main`
- [ ] Interactive desktop check (run `npm run dev` in interactive Windows session): confirm live `screenshot`, `read_ui`, `focus_window`, and an approved `type_text` step in `ApprovalDialog` (background agent shell has no foreground window / GDI screen access)

### Phase 3 — Voice (`completed` — live mic test pending interactive session)
- [x] Backend voice deps installed: `faster-whisper==1.2.1` (`ctranslate2`, `onnxruntime`, `tokenizers<1`), `piper-tts==1.9.2`, `numpy`, `sounddevice`
- [x] Pure-NumPy RMS/energy VAD (`backend/voice/vad.py`) with 16-bit PCM WAV codec (zero C++ build tools needed)
- [x] Lazy-loading `SpeechToText` (`backend/voice/stt.py`, CPU `int8`, idle unload)
- [x] Offline `TextToSpeech` (`backend/voice/tts.py`, Piper ONNX primary supporting `piper_tts`/`piper` + Windows SAPI5 offline fallback)
- [x] Optional `WakeWordDetector` stub behind `WAKEWORD_ENABLED=false` (`backend/voice/wakeword.py`)
- [x] REST routes `GET /voice/status`, `POST /voice/transcribe` (raw `audio/wav`, 10 MB cap), `POST /voice/speak` (`audio/wav` + `X-JARVIS-TTS-Engine`)
- [x] Frontend `AudioRecorder` (16 kHz mono PCM16 WAV), `SpeechPlayer` (interruptible WAV playback), `VoiceButton`, Auto-Speak toggle in topbar, Emergency STOP cancels speech & recording
- [x] Fixed `piper_tts` import compatibility (no deprecation warning in `piper-tts` 1.9.2)
- [x] Fixed Windows backend cleanup in `electron/main.ts` (`taskkill /pid <pid> /T /F` so `.venv` shim and child `python.exe` both exit and stale backends don't block port `8765`)

#### Phase 3 Verification Checklist
- [x] `ruff check .` passes — All checks passed
- [x] `pytest` passes — 26/26 passed (0 warnings)
- [x] `npm run typecheck` passes
- [x] `npm test` passes — 8/8 passed (`vitest`)
- [x] `npm run build` succeeds
- [x] Live `/voice/status` confirms `faster-whisper` (`cpu`, `int8`, lazy), `piper_installed=true`, `sapi5_available=true`, `wakeword.enabled=false`
- [x] Live `/voice/speak` verified on `127.0.0.1:8765` (`200`, `sapi5`, `101662 bytes`, `RIFF` WAV header)
- [x] Committed & pushed to `origin/main`
- [x] Interactive mic check verified by user (`npm run dev`, mic button enabled and working!)
- [ ] Optional Piper voice upgrade: place any `.onnx` + `.onnx.json` Piper voice model in `resources/voices/` to switch automatically from `sapi5` to `piper`

### Phase 4 — Browser & File Agent (`completed`)
- [x] Backend deps installed: `playwright==1.66.1`, `pypdf==5.9.0`, `send2trash==1.8.3`
- [x] `PathGuard` (`backend/security/path_guard.py`) enforcing allowed roots, symlink resolution, traversal & protected-dir blocking
- [x] File & document tools: `search_files`, `read_file` (text + PDF via `pypdf`), `find_duplicates` (SHA-256), `rename_file`, `create_document`, `organize_files`, `delete_files` (Recycle Bin via `send2trash`)
- [x] Playwright browser tools (`backend/tools/browser.py`): `browser_open`, `browser_search`, `browser_extract`, `browser_fill_form`, `browser_download` (http/https scheme check, confirmation tiers, no CAPTCHA/auth bypass)
- [x] 21 total tools registered in `ToolRegistry` and wired in `backend/main.py`
- [x] Note: run `backend\.venv\Scripts\playwright.exe install chromium` once to enable live Chromium launches

#### Phase 4 Verification Checklist
- [x] `ruff check .` passes — All checks passed
- [x] `pytest` passes — 32/32 passed (`test_path_guard.py`, `test_file_ops.py`, `test_browser.py`, plus all Phase 1–3 tests)
- [x] Committed & pushed to `origin/main`

### Phase 5 — Memory & Advanced Agent (`completed`)
- [x] SQLite numbered migration runner (`backend/memory/db.py`, `migrations/001_initial.sql`) with full schema (`conversations`, `messages`, `tasks`, `task_steps`, `preferences`, `workflows`, `audit_log`, `memory_notes`)
- [x] `MemoryRepository` (`backend/memory/repository.py`) with full CRUD & foreign-key integrity
- [x] Memory tools (`backend/tools/memory_tool.py`): `remember` (`write`), `recall` (`read`)
- [x] Strict `CommandAllowlist` (`backend/security/command_allowlist.py`, `backend/config/allowed_commands.json`) + `run_terminal` / `run_tests` (`terminal` tier, `shell=False`, `PathGuard` cwd)
- [x] REST routes (`backend/api/routes_memory.py`): `/conversations`, `/memory/preferences/{key}`, `/memory/notes`, `/workflows` + `/workflows/{id}/run`
- [x] Specialized planner modes (`default`, `developer`, `research`) with injected memory notes & recent conversation history
- [x] Bounded retry with backoff for safe `READ` tools + task/message persistence in `TaskOrchestrator` + `submit_plan` for workflow replay
- [x] Frontend `MemoryPanel` drawer (notes CRUD + workflow run/delete) and Planner Mode selector (`Default` / `Developer` / `Research`)
- [x] Fixed `vitest.config.ts` `include` scope so Vitest ignores Playwright template `.spec.ts` files inside `backend/.venv/`

#### Phase 5 Verification Checklist
- [x] `ruff check .` passes — All checks passed
- [x] `pytest` passes — 35/35 passed (0 warnings)
- [x] `npm run typecheck` passes
- [x] `npm test` passes — 9/9 passed (`vitest`)
- [x] `npm run build` succeeds
- [x] Live Phase 5 backend smoke test confirmed `ok`, `ollama=True`, `model=qwen2.5:3b-instruct`, `tools=25`, `/memory/notes`, `/workflows`, `/conversations`
- [x] Committed & pushed to `origin/main`

### Phase 6 — Hardening (`pending`)
- [ ] Automated test coverage (`pytest-cov` + `vitest --coverage`) & security regression suite
- [ ] Startup & CPU performance optimization
- [ ] Windows installer (`.exe`, NSIS) with bundled backend
- [ ] Final documentation & CI workflow

### Phase 7 — Multilingual Hindi, Hinglish & English Voice + Continuous Conversation (`completed` — live mic test checklist ready)
- [x] Automatic language detection & careful normalization (`backend/voice/multilingual.py`): English, Devanagari Hindi, Romanized Hinglish (preserves app/tech names like `Chrome`, `YouTube`, `MrBeast`, `SearchX`)
- [x] Multilingual pre-LLM interruption detector (`"stop"`, `"ruko"`, `"bas karo"`, `"cancel it"`, `"ye mat karo"`, `"ek minute"` + Devanagari) + `POST /voice/interrupt`
- [x] Wake-word & exit phrases (`"Hey JARVIS"`, `"JARVIS suno"`, `"Goodbye JARVIS"`, `"JARVIS band ho jao"`, `"Stop listening"`)
- [x] Upgraded `faster-whisper` STT (`auto` / `hinglish` / `hi` / `en`) with `MULTILINGUAL_INITIAL_PROMPT` biasing & dynamic `set_model()`
- [x] TTS priority chain (`backend/voice/tts.py`): **Piper ONNX** (Hindi preferred when installed) → **optional opt-in `edge-tts`** (`online_tts_enabled=false` default, privacy toggle) → **Windows SAPI5** offline fallback
- [x] `adjust_volume` tool (`backend/tools/system_control.py`, **`read` tier**, safe 0–100% Windows media keys via `ctypes`, zero shell) — **26 total tools**
- [x] SQLite-persisted settings (`GET /settings`, `PUT /settings`, `backend/services/settings_service.py`)
- [x] Multilingual planner prompt with Hindi/Hinglish examples, contextual follow-up `conversation_id`, and `spoken_summary` language-aware replies
- [x] Frontend `ContinuousVoiceLoop` (`src/lib/audio.ts`, local RMS VAD gating, never sends idle audio to LLM), Wake-Word / Live Conversation toggle, `SettingsPanel`, persistent `conversationId`, self-echo pause during TTS, independent Emergency STOP

#### Phase 7 Verification Checklist
- [x] `ruff check .` passes — All checks passed
- [x] `pytest` passes — 43/43 passed (0 warnings)
- [x] `npm run typecheck` passes
- [x] `npm test` passes — 10/10 passed (`vitest`)
- [x] `npm run build` succeeds
- [x] Optional `edge-tts==7.4.2` installed cleanly and verified off by default (`online_tts_enabled=false` → `sapi5`; opt-in `true` → `edge-tts`)
- [x] Live Ollama Hinglish planning verified with `qwen2.5:3b-instruct`:
  - `"Chrome kholo"` → `launch_app({'app_name': 'chrome'})`
  - `"Volume thoda kam karo"` → `adjust_volume({'action': 'down', 'amount': 10})` (`read` tier)
- [x] Committed & pushed to `origin/main`
- [ ] Real Windows microphone recording check (manual — non-interactive agent shell cannot record physical mic): test `"Hey JARVIS"`, `"Chrome kholo"`, `"Volume thoda kam karo"`, `"Ruko"`, `"Goodbye JARVIS"` and evaluate `base` vs `small` Whisper accuracy on your voice/accent
- [ ] Optional Hindi Piper ONNX voice: drop free `.onnx` + `.onnx.json` model (e.g. `hi_IN-priyamvada-medium`) into `resources/voices/` to enable natural offline Hindi TTS
