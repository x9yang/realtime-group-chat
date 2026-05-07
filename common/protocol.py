import json
import time
from common.constants import (
    ALL_MESSAGE_TYPES,
    MSG_TYPE_REGISTER,
    MSG_TYPE_LOGIN,
    MSG_TYPE_SEND_MSG,
    MSG_TYPE_CREATE_GROUP,
    MSG_TYPE_JOIN_GROUP,
    MSG_TYPE_LEAVE_GROUP,
    MSG_TYPE_GET_HISTORY,
    MSG_TYPE_ERROR,
    ERROR_PARSE,
    ERROR_MISSING_TYPE,
    ERROR_UNKNOWN_TYPE,
    ERROR_MISSING_FIELD,
    VALID_MSG_TYPES,
)

_REQUIRED_FIELDS = {
    MSG_TYPE_REGISTER: ["username", "password"],
    MSG_TYPE_LOGIN: ["username", "password"],
    MSG_TYPE_SEND_MSG: ["content", "msg_type"],
    MSG_TYPE_CREATE_GROUP: ["group_name"],
    MSG_TYPE_JOIN_GROUP: ["group_id"],
    MSG_TYPE_LEAVE_GROUP: ["group_id"],
    MSG_TYPE_GET_HISTORY: ["session_id", "session_type"],
}


def serialize(msg: dict) -> bytes:
    msg = dict(msg)
    if "ts" not in msg:
        msg["ts"] = time.time()
    return (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8")


def deserialize(line: bytes) -> dict | None:
    try:
        text = line.decode("utf-8").strip()
        if not text:
            return None
        return json.loads(text)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def validate(msg: dict) -> tuple[bool, str | None]:
    if "type" not in msg:
        return False, ERROR_MISSING_TYPE

    msg_type = msg["type"]

    if msg_type not in ALL_MESSAGE_TYPES:
        return False, ERROR_UNKNOWN_TYPE

    required = _REQUIRED_FIELDS.get(msg_type, [])
    for field in required:
        if field not in msg:
            return False, ERROR_MISSING_FIELD

    if msg_type == MSG_TYPE_SEND_MSG:
        if "to_group" not in msg and "to_user" not in msg:
            return False, ERROR_MISSING_FIELD
        if msg.get("msg_type") not in VALID_MSG_TYPES:
            return False, ERROR_MISSING_FIELD

    return True, None


def make_error(code: str, message: str = "") -> dict:
    return {"type": MSG_TYPE_ERROR, "code": code, "message": message}
