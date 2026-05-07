from dataclasses import dataclass
import time


@dataclass
class ChatMessage:
    msg_id: str
    from_user: str
    content: str
    msg_type: str = "text"
    timestamp: float = 0.0
    is_mine: bool = False


@dataclass
class Session:
    session_id: str
    session_type: str  # "group" or "private"
    display_name: str
    unread_count: int = 0
    last_active: float = 0.0


class SessionManager:
    def __init__(self):
        self._sessions: dict[str, Session] = {}
        self._messages: dict[str, list[ChatMessage]] = {}
        self._active_session_id: str | None = None

    @property
    def active_session_id(self) -> str | None:
        return self._active_session_id

    def switch_to(self, session_id: str):
        if session_id in self._sessions:
            self._sessions[session_id].unread_count = 0
            self._sessions[session_id].last_active = time.time()
            self._active_session_id = session_id

    def add_session(self, session_id: str, session_type: str, display_name: str):
        if session_id not in self._sessions:
            self._sessions[session_id] = Session(
                session_id=session_id,
                session_type=session_type,
                display_name=display_name,
                last_active=time.time(),
            )
            self._messages[session_id] = []

    def remove_session(self, session_id: str):
        self._sessions.pop(session_id, None)
        self._messages.pop(session_id, None)
        if self._active_session_id == session_id:
            self._active_session_id = None

    def add_message(self, msg: ChatMessage, session_id: str):
        if session_id not in self._messages:
            self._messages[session_id] = []
        self._messages[session_id].append(msg)
        if session_id != self._active_session_id and session_id in self._sessions:
            self._sessions[session_id].unread_count += 1

    def get_messages(self, session_id: str) -> list[ChatMessage]:
        return self._messages.get(session_id, [])

    def get_sessions(self) -> list[Session]:
        groups = [s for s in self._sessions.values() if s.session_type == "group"]
        privates = [s for s in self._sessions.values() if s.session_type == "private"]
        groups.sort(key=lambda s: s.last_active, reverse=True)
        privates.sort(key=lambda s: s.last_active, reverse=True)
        return groups + privates

    def get_unread_count(self, session_id: str) -> int:
        s = self._sessions.get(session_id)
        return s.unread_count if s else 0
