"""WebSocket connection manager for realtime notifications and updates.

Single-process implementation. For multi-replica deployments, swap the
in-memory registry for a Redis pub/sub fan-out (the public API of this
class stays the same).
"""
import asyncio
import threading
from collections import defaultdict

from fastapi import WebSocket


class WebSocketManager:
    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, user_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        with self._lock:
            self._connections[user_id].add(websocket)
        if self._loop is None:
            self._loop = asyncio.get_running_loop()

    def disconnect(self, user_id: str, websocket: WebSocket) -> None:
        with self._lock:
            self._connections[user_id].discard(websocket)
            if not self._connections[user_id]:
                self._connections.pop(user_id, None)

    async def send_to_user(self, user_id: str, payload: dict) -> None:
        with self._lock:
            sockets = list(self._connections.get(user_id, ()))
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(user_id, ws)

    def send_to_user_threadsafe(self, user_id: str, payload: dict) -> None:
        """Safe to call from sync request handlers and background jobs."""
        if self._loop is None or self._loop.is_closed():
            return
        with self._lock:
            has_conn = user_id in self._connections
        if not has_conn:
            return
        asyncio.run_coroutine_threadsafe(self.send_to_user(user_id, payload), self._loop)

    def online_user_ids(self) -> list[str]:
        with self._lock:
            return list(self._connections.keys())


ws_manager = WebSocketManager()
