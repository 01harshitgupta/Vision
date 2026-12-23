# DEVELOPMENT.md — JARVIS Progress Tracker

## Repository & Environment
- **Git remote:** `https://github.com/01harshitgupta/Vision.git` (`main`)
- **Host OS:** Windows 11 Home Single Language (x64, build 26300)
- **CPU / RAM:** Intel Core Ultra 5 225H (14 cores) / 15.2 GB RAM
- **Node / npm:** v26.14.0 / 11.21.3
- **Python (backend venv):** 3.12.10 (`py -3.12 -m venv backend\.venv`)
- **Ollama:** Not yet installed on host machine (handled gracefully; required for live NL planning)

---

## Phases

### Phase 1 — Foundation (`completed` — pending live Ollama install for NL "open notepad" check)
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
- [x] Committed & pushed to `origin/main`

#### Phase 1 Manual Verification Checklist
- [x] `pytest` passes — 12/12 passed (planner, registry, app_launcher, orchestrator, API/WS)
- [x] `ruff check .` passes — All checks passed
- [x] `npm run typecheck` passes (both `tsconfig.node.json` and `tsconfig.web.json`)
- [x] `npm test` passes — 4/4 passed (`vitest`)
- [x] `npm run build` succeeds (`out/main/main.js`, `out/preload/preload.js`, `out/renderer/`)
- [x] Backend starts on `127.0.0.1:8765` and `/health` + `/tools` respond cleanly
- [x] Electron binary resolved at `node_modules\electron\dist\electron.exe`
- [ ] Interactive GUI check: run `npm run dev` to visually confirm Electron window spawns backend & connects WS
- [ ] Live LLM check: install Ollama (`winget install Ollama.Ollama`), run `ollama pull qwen2.5:3b-instruct`, then type `"open notepad"` in the UI

#### Notes / Environment Findings
- **npm 11 + Node v26:** Postinstall scripts are skipped by default (`electron` and `esbuild`). If `node_modules\electron\dist\electron.exe` is missing after `npm install`, extract the cached `electron-v33*.zip` from `%LOCALAPPDATA%\electron\Cache` into `node_modules\electron\dist` and write `electron.exe` to `node_modules\electron\path.txt` (or run `npm install-scripts approve electron esbuild`).
- **Build entry mismatch fixed:** `electron-vite` emits `out/main/main.js` and `out/preload/preload.js`; `package.json` `main` and `electron/main.ts` `preload` were updated to match.
- **Starlette deprecation warning:** `TestClient` emits a non-blocking warning about `httpx` vs `httpx2` in the latest Starlette; runtime behavior is unaffected.

### Phase 2 — Desktop Automation (`pending`)
- [ ] Keyboard/mouse tools (`pyautogui` with failsafe)
- [ ] UI automation (`pywinauto` UIA backend)
- [ ] Screenshot capture (`Pillow`) & `read_ui`
- [ ] Post-action verification engine
- [ ] Permission manager (tiers + approval dialog over WS)
- [ ] Audit log

### Phase 3 — Voice (`pending`)
- [ ] `faster-whisper` (CPU, int8) STT
- [ ] Piper (ONNX) TTS
- [ ] VAD (`webrtcvad` / `silero-vad`)
- [ ] Push-to-talk + interrupt/stop
- [ ] Optional wake word (`openwakeword`)

### Phase 4 — Browser & File Agent (`pending`)
- [ ] Playwright Chromium browser tools
- [ ] Path guard & file search/read/organize/dedupe/document generation
- [ ] PDF reading (`pypdf` / `pdfplumber`)

### Phase 5 — Memory & Advanced Agent (`pending`)
- [ ] SQLite persistence with numbered SQL migrations
- [ ] Multi-step task execution with retry/recovery
- [ ] Reusable workflows save/replay
- [ ] Specialized planner modes (developer, research)

### Phase 6 — Hardening (`pending`)
- [ ] Full test coverage & security testing
- [ ] Startup & CPU performance optimization
- [ ] Windows installer (`.exe`, NSIS) with bundled backend
- [ ] Final documentation & CI workflow
