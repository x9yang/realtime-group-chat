from dataclasses import dataclass


@dataclass
class User:
    id: int
    username: str
    password_hash: str
    created_at: float = 0.0


@dataclass
class Group:
    id: str
    name: str
    owner_id: int
    created_at: float = 0.0


@dataclass
class Message:
    id: str
    from_user_id: int
    content: str
    msg_type: str = "text"
    to_group_id: str | None = None
    to_user_id: int | None = None
    ts: float = 0.0


@dataclass
class SessionInfo:
    user_id: int
    username: str
    token: str
    last_pong: float = 0.0
