"""In-process real-time hub for live code streaming, chat, presence, and WebRTC signaling."""
import asyncio
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from fastapi import WebSocket

from .models import now
from .timeutil import iso


@dataclass
class Peer:
    peer_id: str
    role: str  # "candidate" | "interviewer"
    name: str
    ws: WebSocket
    in_call: bool = False
    media_state: Dict[str, bool] = field(default_factory=lambda: {"audio": False, "video": False, "screen": False})
    joined_at: str = field(default_factory=lambda: iso(now()))

    def summary(self) -> Dict[str, Any]:
        return {
            "peer_id": self.peer_id,
            "role": self.role,
            "name": self.name,
            "in_call": self.in_call,
            "media_state": dict(self.media_state),
            "joined_at": self.joined_at,
        }


class RoomManager:
    def __init__(self) -> None:
        self.rooms: Dict[str, Dict[str, Peer]] = {}
        self.code_cache: Dict[str, Dict[str, Any]] = {}
        self.run_cache: Dict[str, Dict[str, Any]] = {}
        self.whiteboard_ops: Dict[str, List[Dict[str, Any]]] = {}
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def participants(self, room_id: str) -> List[Dict[str, Any]]:
        return [p.summary() for p in self.rooms.get(room_id, {}).values()]

    async def join(self, room_id: str, peer_id: str, role: str, name: str, ws: WebSocket) -> Peer:
        peer = Peer(peer_id=peer_id, role=role, name=name, ws=ws)
        self.rooms.setdefault(room_id, {})[peer_id] = peer
        await self.broadcast(room_id, {"type": "presence", "participants": self.participants(room_id)})
        return peer

    async def leave(self, room_id: str, peer_id: str) -> None:
        room = self.rooms.get(room_id)
        if not room:
            return
        peer = room.pop(peer_id, None)
        if not room:
            self.rooms.pop(room_id, None)
        if peer:
            if peer.in_call:
                await self.broadcast(room_id, {"type": "call_leave", "from": peer_id})
            await self.broadcast(room_id, {"type": "peer_left", "peer_id": peer_id, "role": peer.role})
            await self.broadcast(room_id, {"type": "presence", "participants": self.participants(room_id)})

    async def broadcast(
        self,
        room_id: str,
        payload: Dict[str, Any],
        exclude_peer_id: Optional[str] = None,
        role_filter: Optional[str] = None,
    ) -> None:
        peers = list(self.rooms.get(room_id, {}).values())
        dead: List[str] = []
        for p in peers:
            if exclude_peer_id and p.peer_id == exclude_peer_id:
                continue
            if role_filter and p.role != role_filter:
                continue
            try:
                await p.ws.send_json(payload)
            except Exception:
                dead.append(p.peer_id)
        for pid in dead:
            room = self.rooms.get(room_id)
            if room:
                room.pop(pid, None)

    async def send_to(self, room_id: str, target_peer_id: str, payload: Dict[str, Any]) -> bool:
        peer = self.rooms.get(room_id, {}).get(target_peer_id)
        if not peer:
            return False
        try:
            await peer.ws.send_json(payload)
            return True
        except Exception:
            self.rooms.get(room_id, {}).pop(target_peer_id, None)
            return False

    def broadcast_sync(
        self,
        room_id: str,
        payload: Dict[str, Any],
        exclude_peer_id: Optional[str] = None,
        role_filter: Optional[str] = None,
    ) -> None:
        """Best-effort broadcast from synchronous FastAPI route handlers."""
        if not self.rooms.get(room_id):
            return
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            asyncio.run_coroutine_threadsafe(
                self.broadcast(room_id, payload, exclude_peer_id=exclude_peer_id, role_filter=role_filter),
                loop,
            )
        except RuntimeError:
            pass

    def update_code(self, room_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        snap = {
            "question_id": data.get("question_id"),
            "code": data.get("code", ""),
            "cursor_line": data.get("cursor_line"),
            "cursor_col": data.get("cursor_col"),
            "updated_at": data.get("updated_at") or iso(now()),
        }
        self.code_cache[room_id] = snap
        return snap

    def get_code(self, room_id: str) -> Optional[Dict[str, Any]]:
        return self.code_cache.get(room_id)

    def update_run(self, room_id: str, run_data: Dict[str, Any]) -> Dict[str, Any]:
        snap = {**run_data, "updated_at": iso(now())}
        self.run_cache[room_id] = snap
        return snap

    def get_run(self, room_id: str) -> Optional[Dict[str, Any]]:
        return self.run_cache.get(room_id)

    def add_whiteboard_op(self, room_id: str, op: Dict[str, Any]) -> Dict[str, Any]:
        ops = self.whiteboard_ops.setdefault(room_id, [])
        ops.append(op)
        if len(ops) > 500:
            del ops[:-500]
        return op

    def undo_whiteboard_op(self, room_id: str) -> List[Dict[str, Any]]:
        ops = self.whiteboard_ops.get(room_id)
        if ops:
            ops.pop()
        return list(ops or [])

    def clear_whiteboard(self, room_id: str) -> None:
        self.whiteboard_ops[room_id] = []

    def get_whiteboard(self, room_id: str) -> List[Dict[str, Any]]:
        return list(self.whiteboard_ops.get(room_id, []))


hub = RoomManager()
