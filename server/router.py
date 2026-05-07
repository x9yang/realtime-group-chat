import uuid
import time
import logging
import aiosqlite
from common.protocol import make_error, validate
from common.constants import (
    MSG_TYPE_REGISTER, MSG_TYPE_LOGIN, MSG_TYPE_LOGOUT,
    MSG_TYPE_CREATE_GROUP, MSG_TYPE_JOIN_GROUP, MSG_TYPE_LEAVE_GROUP,
    MSG_TYPE_LIST_GROUPS, MSG_TYPE_SEND_MSG, MSG_TYPE_GET_HISTORY,
    MSG_TYPE_GET_ONLINE, MSG_TYPE_PING,
    MSG_TYPE_REGISTER_RESULT, MSG_TYPE_LOGIN_RESULT, MSG_TYPE_NEW_MSG,
    MSG_TYPE_GROUP_LIST, MSG_TYPE_GROUP_INFO, MSG_TYPE_USER_STATUS,
    MSG_TYPE_HISTORY, MSG_TYPE_ONLINE_USERS, MSG_TYPE_ERROR, MSG_TYPE_PONG,
    ERROR_UNKNOWN_TYPE, ERROR_INTERNAL, ERROR_NOT_FOUND,
)

logger = logging.getLogger("chat.router")


class MessageRouter:
    def __init__(self, db: aiosqlite.Connection, auth_mgr, group_mgr, conn_mgr):
        self._db = db
        self._auth = auth_mgr
        self._groups = group_mgr
        self._conn = conn_mgr
        self._pong_callback = None
        self._handlers = {
            MSG_TYPE_REGISTER: self._handle_register,
            MSG_TYPE_LOGIN: self._handle_login,
            MSG_TYPE_LOGOUT: self._handle_logout,
            MSG_TYPE_CREATE_GROUP: self._handle_create_group,
            MSG_TYPE_JOIN_GROUP: self._handle_join_group,
            MSG_TYPE_LEAVE_GROUP: self._handle_leave_group,
            MSG_TYPE_LIST_GROUPS: self._handle_list_groups,
            MSG_TYPE_SEND_MSG: self._handle_send_msg,
            MSG_TYPE_GET_HISTORY: self._handle_get_history,
            MSG_TYPE_GET_ONLINE: self._handle_get_online,
            MSG_TYPE_PING: self._handle_ping,
            MSG_TYPE_PONG: self._handle_pong,
        }

    async def dispatch(self, msg: dict, user_id: int | None) -> list[tuple[int | str, dict]]:
        ok, err_code = validate(msg)
        if not ok:
            return [(user_id, make_error(err_code, "validation failed"))]

        msg_type = msg["type"]
        handler = self._handlers.get(msg_type)
        if handler is None:
            return [(user_id, make_error(ERROR_UNKNOWN_TYPE, f"unknown type: {msg_type}"))]

        try:
            return await handler(msg, user_id)
        except Exception as e:
            logger.exception(f"Handler error for {msg_type}")
            return [(user_id, make_error(ERROR_INTERNAL, str(e)))]

    async def _handle_register(self, msg, _uid):
        ok, err = await self._auth.register(msg["username"], msg["password"])
        return [(None, {"type": MSG_TYPE_REGISTER_RESULT, "ok": ok, "error": err})]

    async def _handle_login(self, msg, _uid):
        ok, token_or_err = await self._auth.login(msg["username"], msg["password"])
        results = [(None, {"type": MSG_TYPE_LOGIN_RESULT, "ok": ok, "token": token_or_err})]
        if ok:
            uid = self._auth.get_user_id(token_or_err)
            username = self._auth.get_username(uid)
            results.append(("*", {"type": MSG_TYPE_USER_STATUS, "username": username, "online": True}))
        return results

    async def _handle_logout(self, msg, uid):
        if uid is None:
            return [(None, make_error("AUTH_ERROR", "not logged in"))]
        username = self._auth.get_username(uid)
        token = self._auth.get_token(uid)
        if token:
            await self._auth.logout(token)
        return [("*", {"type": MSG_TYPE_USER_STATUS, "username": username, "online": False})]

    async def _handle_create_group(self, msg, uid):
        if uid is None:
            return [(None, make_error("AUTH_ERROR", "not logged in"))]
        gid = await self._groups.create_group(msg["group_name"], uid)
        info = await self._groups.get_group_info(gid)
        return [(None, {"type": MSG_TYPE_GROUP_INFO, **info})]

    async def _handle_join_group(self, msg, uid):
        if uid is None:
            return [(None, make_error("AUTH_ERROR", "not logged in"))]
        ok = await self._groups.join_group(msg["group_id"], uid)
        if not ok:
            return [(None, make_error(ERROR_NOT_FOUND, "group not found or already member"))]
        info = await self._groups.get_group_info(msg["group_id"])
        results = [(None, {"type": MSG_TYPE_GROUP_INFO, **info})]
        for member_id in info["members"]:
            if member_id != uid:
                results.append((member_id, {"type": MSG_TYPE_GROUP_INFO, **info}))
        return results

    async def _handle_leave_group(self, msg, uid):
        if uid is None:
            return [(None, make_error("AUTH_ERROR", "not logged in"))]
        ok = await self._groups.leave_group(msg["group_id"], uid)
        if not ok:
            return [(None, make_error(ERROR_NOT_FOUND, "not a member"))]
        info = await self._groups.get_group_info(msg["group_id"])
        return [(None, {"type": MSG_TYPE_GROUP_INFO, **info})]

    async def _handle_list_groups(self, msg, uid):
        groups = await self._groups.list_groups()
        return [(None, {"type": MSG_TYPE_GROUP_LIST, "groups": groups})]

    async def _handle_send_msg(self, msg, uid):
        if uid is None:
            return [(None, make_error("AUTH_ERROR", "not logged in"))]
        msg_id = uuid.uuid4().hex[:16]
        from_user = self._auth.get_username(uid)
        now = time.time()
        to_group = msg.get("to_group")
        to_user = msg.get("to_user")
        out = {
            "type": MSG_TYPE_NEW_MSG,
            "msg_id": msg_id,
            "from_user": from_user,
            "content": msg["content"],
            "msg_type": msg["msg_type"],
            "ts": now,
        }
        to_user_id = None
        if to_group:
            await self._db.execute(
                "INSERT INTO messages (id, from_user_id, to_group_id, content, msg_type, ts) VALUES (?, ?, ?, ?, ?, ?)",
                (msg_id, uid, to_group, msg["content"], msg["msg_type"], now),
            )
            out["to_group"] = to_group
            await self._db.commit()
            members = await self._groups.get_members(to_group)
            results = []
            for m_uid in members:
                results.append((m_uid, out))
            return results
        elif to_user:
            cursor = await self._db.execute("SELECT id FROM users WHERE username = ?", (to_user,))
            row = await cursor.fetchone()
            if row is None:
                return [(uid, make_error(ERROR_NOT_FOUND, "user not found"))]
            to_user_id = row["id"]
            await self._db.execute(
                "INSERT INTO messages (id, from_user_id, to_user_id, content, msg_type, ts) VALUES (?, ?, ?, ?, ?, ?)",
                (msg_id, uid, to_user_id, msg["content"], msg["msg_type"], now),
            )
            out["to_user"] = to_user
            await self._db.commit()
            return [(uid, out), (to_user_id, out)]
        else:
            return [(uid, make_error("MISSING_FIELD", "need to_group or to_user"))]

    async def _handle_get_history(self, msg, uid):
        if uid is None:
            return [(None, make_error("AUTH_ERROR", "not logged in"))]
        sid = msg["session_id"]
        stype = msg["session_type"]
        limit = int(msg.get("limit", 50))
        before_ts = msg.get("before_ts", time.time())
        if stype == "group":
            cursor = await self._db.execute(
                """SELECT m.id, m.from_user_id, u.username, m.content, m.msg_type, m.ts
                   FROM messages m JOIN users u ON m.from_user_id = u.id
                   WHERE m.to_group_id = ? AND m.ts < ?
                   ORDER BY m.ts DESC LIMIT ?""",
                (sid, before_ts, limit),
            )
        else:
            target_user = sid.replace("private:", "")
            cursor_self = await self._db.execute("SELECT id FROM users WHERE username = ?", (target_user,))
            row = await cursor_self.fetchone()
            if row is None:
                return [(uid, {"type": MSG_TYPE_HISTORY, "session_id": sid, "messages": []})]
            target_uid = row["id"]
            cursor = await self._db.execute(
                """SELECT m.id, m.from_user_id, u.username, m.content, m.msg_type, m.ts
                   FROM messages m JOIN users u ON m.from_user_id = u.id
                   WHERE ((m.from_user_id = ? AND m.to_user_id = ?)
                      OR (m.from_user_id = ? AND m.to_user_id = ?))
                     AND m.to_group_id IS NULL AND m.ts < ?
                   ORDER BY m.ts DESC LIMIT ?""",
                (uid, target_uid, target_uid, uid, before_ts, limit),
            )
        rows = await cursor.fetchall()
        messages = [
            {"msg_id": r["id"], "from_user": r["username"], "content": r["content"],
             "msg_type": r["msg_type"], "ts": r["ts"]}
            for r in reversed(rows)
        ]
        return [(uid, {"type": MSG_TYPE_HISTORY, "session_id": sid, "messages": messages})]

    async def _handle_get_online(self, msg, uid):
        users = self._auth.get_online_users()
        return [(uid, {"type": MSG_TYPE_ONLINE_USERS, "users": users})]

    async def _handle_ping(self, msg, uid):
        return [(uid, {"type": MSG_TYPE_PONG})]

    async def _handle_pong(self, msg, uid):
        if self._pong_callback and uid is not None:
            self._pong_callback(uid)
        return [(uid, {"type": MSG_TYPE_PONG})]
