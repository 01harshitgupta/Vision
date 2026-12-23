"""WebSocket connection manager and /ws endpoint."""

from __future__ import annotations

import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from agent.schemas import WSEvent

logger = logging.getLogger(__name__)

router = APIRouter()


class WebSocketManager:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.add(websocket)
        logger.info("WS client connected (total=%d)", len(self._connections))

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)
        logger.info("WS client disconnected (total=%d)", len(self._connections))

    async def broadcast(self, event: WSEvent) -> None:
        if not self._connections:
            return
        payload = event.model_dump(mode="json")
        stale: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_json(payload)
            except Exception:  # noqa: BLE001 - drop dead sockets safely
                stale.append(ws)
        for ws in stale:
            self._connections.discard(ws)


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    manager: WebSocketManager = websocket.app.state.ws_manager
    orchestrator = websocket.app.state.orchestrator
    await manager.connect(websocket)

    # Send current agent state immediately on connect so UI syncs cleanly
    initial = WSEvent(
        type="status",
        payload={
            "state": orchestrator.state.value,
            "message": "Connected to JARVIS backend",
            "task_id": orchestrator.active_task_id,
        },
    )
    await websocket.send_json(initial.model_dump(mode="json"))

    try:
        while True:
            # Handle simple ping keepalives; commands arrive over REST
            data = await websocket.receive_json()
            if isinstance(data, dict) and data.get("type") == "ping":
                await websocket.send_json(WSEvent(type="pong", payload={}).model_dump(mode="json"))
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:  # noqa: BLE001
        manager.disconnect(websocket)
