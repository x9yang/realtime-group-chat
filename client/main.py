import asyncio
from textual.app import App
from client.screens.login import LoginScreen
from client.screens.chat import ChatScreen
from client.network import ChatClient
from client.session import SessionManager, ChatMessage
from client.db import get_db
from common.constants import (
    MSG_TYPE_LOGIN, MSG_TYPE_REGISTER, MSG_TYPE_SEND_MSG,
    MSG_TYPE_NEW_MSG, MSG_TYPE_LOGIN_RESULT, MSG_TYPE_REGISTER_RESULT,
    MSG_TYPE_GROUP_LIST, MSG_TYPE_USER_STATUS,
    MSG_TYPE_HISTORY, MSG_TYPE_LOGOUT, MSG_TYPE_LIST_GROUPS,
    MSG_TYPE_CREATE_GROUP, MSG_TYPE_JOIN_GROUP, MSG_TYPE_LEAVE_GROUP,
    MSG_TYPE_ERROR, MSG_TYPE_PONG, MSG_TYPE_GROUP_INFO,
    MSG_TYPE_ONLINE_USERS, MSG_TYPE_GET_ONLINE,
)


class ChatApp(App):
    BINDINGS = [
        ("ctrl+q", "quit", "退出"),
        ("f1", "show_help", "帮助"),
        ("escape", "focus_input", "输入"),
    ]

    def __init__(self):
        super().__init__()
        self.client = ChatClient()
        self.session_mgr = SessionManager()
        self.local_db = get_db()
        self._chat_screen: ChatScreen | None = None
        self._password: str = ""

    def on_mount(self):
        self.push_screen(LoginScreen())

    def login_requested(self, username: str, password: str):
        self.client.username = username
        asyncio.create_task(self._do_login(username, password))

    def register_requested(self, username: str, password: str):
        self.client.username = username
        asyncio.create_task(self._do_register(username, password))

    async def _do_login(self, username: str, password: str):
        self._password = password
        ok = await self.client.connect()
        if not ok:
            self._get_login_screen().show_error("无法连接到服务器")
            return
        self._setup_handlers()
        await self.client.send({"type": MSG_TYPE_LOGIN, "username": username, "password": password})

    async def _do_register(self, username: str, password: str):
        self._password = password
        ok = await self.client.connect()
        if not ok:
            self._get_login_screen().show_error("无法连接到服务器")
            return
        self._setup_handlers()
        await self.client.send({"type": MSG_TYPE_REGISTER, "username": username, "password": password})

    def _get_login_screen(self):
        for screen in self.screen_stack:
            if isinstance(screen, LoginScreen):
                return screen
        return None

    def _setup_handlers(self):
        self.client.on(MSG_TYPE_LOGIN_RESULT, self._on_login_result)
        self.client.on(MSG_TYPE_REGISTER_RESULT, self._on_register_result)
        self.client.on(MSG_TYPE_NEW_MSG, self._on_new_msg)
        self.client.on(MSG_TYPE_GROUP_LIST, self._on_group_list)
        self.client.on(MSG_TYPE_GROUP_INFO, self._on_group_info)
        self.client.on(MSG_TYPE_USER_STATUS, self._on_user_status)
        self.client.on(MSG_TYPE_HISTORY, self._on_history)
        self.client.on(MSG_TYPE_ONLINE_USERS, self._on_online_users)
        self.client.on(MSG_TYPE_ERROR, self._on_error)
        self.client.on(MSG_TYPE_PONG, lambda _: None)
        self.client.on("__DISCONNECTED__", self._on_disconnected)
        self.client.on("__RECONNECTED__", self._on_reconnected)

    def _on_login_result(self, msg: dict):
        if msg.get("ok"):
            if self._chat_screen is not None:
                # Reconnect scenario — update existing UI
                self._chat_screen.set_connected(True)
                self._chat_screen.add_system_message("已重新连接")
                asyncio.create_task(self.client.send({"type": MSG_TYPE_LIST_GROUPS}))
                asyncio.create_task(self.client.send({"type": MSG_TYPE_GET_ONLINE}))
            else:
                self._enter_chat()
        else:
            if self._chat_screen is not None:
                self._chat_screen.add_system_message(f"重新登录失败: {msg.get('error', '')}")
            else:
                self._get_login_screen().show_error(msg.get("error", "登录失败"))

    def _on_register_result(self, msg: dict):
        if msg.get("ok"):
            self._get_login_screen().show_error("注册成功，请登录")
        else:
            self._get_login_screen().show_error(msg.get("error", "注册失败"))

    def _enter_chat(self):
        for screen in list(self.screen_stack):
            self.pop_screen()
        self._chat_screen = ChatScreen()
        self.push_screen(self._chat_screen)
        # Restore sessions from local DB
        cursor = self.local_db.execute("SELECT * FROM sessions ORDER BY last_active DESC")
        for row in cursor.fetchall():
            sid = row["session_id"]
            self.session_mgr.add_session(sid, row["session_type"], row["display_name"])
            s = self.session_mgr._sessions[sid]
            s.unread_count = row["unread_count"]
            msg_cursor = self.local_db.execute(
                "SELECT * FROM messages WHERE session_id = ? ORDER BY timestamp ASC",
                (sid,),
            )
            for mr in msg_cursor.fetchall():
                cm = ChatMessage(
                    msg_id=mr["msg_id"], from_user=mr["from_user"],
                    content=mr["content"], msg_type=mr["msg_type"],
                    timestamp=mr["timestamp"], is_mine=bool(mr["is_mine"]),
                )
                self.session_mgr._messages.setdefault(sid, []).append(cm)
        self._chat_screen.update_sessions(self.session_mgr.get_sessions())
        # Request group list
        asyncio.create_task(self.client.send({"type": MSG_TYPE_LIST_GROUPS}))
        # Start read loop
        asyncio.create_task(self.client.read_loop())

    def _on_new_msg(self, msg: dict):
        to_group = msg.get("to_group")
        to_user = msg.get("to_user")
        from_user = msg.get("from_user", "")
        if to_group:
            sid = to_group
            stype = "group"
            dname = to_group
        elif to_user:
            # From my perspective: if I sent it, session is with to_user; if I received it, session is with from_user
            if from_user == self.client.username:
                sid = f"private:{to_user}"
                dname = to_user
            else:
                sid = f"private:{from_user}"
                dname = from_user
            stype = "private"
        else:
            return

        is_mine = (from_user == self.client.username)
        cm = ChatMessage(
            msg_id=msg["msg_id"], from_user=from_user,
            content=msg["content"], msg_type=msg["msg_type"],
            timestamp=msg.get("ts", 0), is_mine=is_mine,
        )
        if sid not in self.session_mgr._sessions:
            self.session_mgr.add_session(sid, stype, dname)
        self.session_mgr.add_message(cm, sid)
        # Persist to local DB
        self.local_db.execute(
            "INSERT OR IGNORE INTO messages (msg_id, session_id, session_type, from_user, content, msg_type, timestamp, is_mine) VALUES (?,?,?,?,?,?,?,?)",
            (cm.msg_id, sid, stype, cm.from_user, cm.content, cm.msg_type, cm.timestamp, int(cm.is_mine)),
        )
        self.local_db.execute(
            "INSERT OR REPLACE INTO sessions (session_id, session_type, display_name, unread_count, last_active) VALUES (?,?,?,?,unixepoch())",
            (sid, stype, dname, self.session_mgr.get_unread_count(sid)),
        )
        self.local_db.commit()
        if self._chat_screen:
            self._chat_screen.update_sessions(self.session_mgr.get_sessions())
            if sid == self.session_mgr.active_session_id:
                self._chat_screen.add_message(from_user, msg["content"], msg["msg_type"])
            else:
                self._chat_screen.mark_unread(sid, self.session_mgr.get_unread_count(sid))

    def _on_group_list(self, msg: dict):
        for g in msg.get("groups", []):
            sid = g["group_id"]
            self.session_mgr.add_session(sid, "group", g["name"])
            self.local_db.execute(
                "INSERT OR REPLACE INTO sessions (session_id, session_type, display_name, unread_count, last_active) VALUES (?,?,?,?,unixepoch())",
                (sid, "group", g["name"], 0),
            )
        self.local_db.commit()
        if self._chat_screen:
            self._chat_screen.update_sessions(self.session_mgr.get_sessions())

    def _on_group_info(self, msg: dict):
        sid = msg.get("group_id", "")
        self.session_mgr.add_session(sid, "group", msg.get("group_name", sid))
        self.local_db.execute(
            "INSERT OR REPLACE INTO sessions (session_id, session_type, display_name, unread_count, last_active) VALUES (?,?,?,?,unixepoch())",
            (sid, "group", msg.get("group_name", sid), 0),
        )
        self.local_db.commit()
        if self._chat_screen:
            self._chat_screen.update_sessions(self.session_mgr.get_sessions())
            self._chat_screen.add_system_message(f"群组 {msg.get('group_name')} 信息已更新")

    def _on_user_status(self, msg: dict):
        username = msg.get("username", "")
        online = msg.get("online", False)
        if self._chat_screen:
            status = "上线" if online else "下线"
            self._chat_screen.add_system_message(f"{username} {status}")

    def _on_history(self, msg: dict):
        if self._chat_screen:
            for m in msg.get("messages", []):
                self._chat_screen.add_message(m["from_user"], m["content"], m["msg_type"])

    def _on_online_users(self, msg: dict):
        if self._chat_screen:
            self._chat_screen.set_online_count(len(msg.get("users", [])))

    def _on_error(self, msg: dict):
        if self._chat_screen:
            self._chat_screen.add_system_message(f"[错误] {msg.get('message', msg.get('code', ''))}")

    def _on_disconnected(self, _=None):
        if self._chat_screen:
            self._chat_screen.set_connected(False)
        asyncio.create_task(self._try_reconnect())

    def _on_reconnected(self, _=None):
        if self._chat_screen:
            self._chat_screen.set_connected(True)
            self._chat_screen.add_system_message("已重新连接")

    async def _try_reconnect(self):
        ok = await self.client.reconnect()
        if ok and self.client.username:
            asyncio.create_task(self.client.read_loop())
            await self.client.send({"type": MSG_TYPE_LOGIN, "username": self.client.username, "password": self._password})

    def message_submitted(self, text: str):
        if text.startswith("/"):
            self._handle_command(text)
            return
        active = self.session_mgr.active_session_id
        if active is None:
            return
        s = self.session_mgr._sessions.get(active)
        if s is None:
            return
        stype = s.session_type
        msg = {"type": MSG_TYPE_SEND_MSG, "content": text, "msg_type": "text"}
        if stype == "group":
            msg["to_group"] = active
        else:
            msg["to_user"] = active.replace("private:", "")
        asyncio.create_task(self.client.send(msg))

    def _handle_command(self, text: str):
        parts = text.split()
        cmd = parts[0].lower()
        if cmd == "/help":
            if self._chat_screen:
                self._chat_screen.add_system_message(
                    "命令: /help /quit /create <name> /join <id> /leave <id> /msg <user> /list /online"
                )
        elif cmd == "/quit":
            asyncio.create_task(self.client.send({"type": MSG_TYPE_LOGOUT}))
            self.exit()
        elif cmd == "/create" and len(parts) > 1:
            name = " ".join(parts[1:])
            asyncio.create_task(self.client.send({"type": MSG_TYPE_CREATE_GROUP, "group_name": name}))
        elif cmd == "/join" and len(parts) > 1:
            asyncio.create_task(self.client.send({"type": MSG_TYPE_JOIN_GROUP, "group_id": parts[1]}))
        elif cmd == "/leave" and len(parts) > 1:
            asyncio.create_task(self.client.send({"type": MSG_TYPE_LEAVE_GROUP, "group_id": parts[1]}))
        elif cmd == "/msg" and len(parts) > 1:
            user = parts[1]
            sid = f"private:{user}"
            self.session_mgr.add_session(sid, "private", user)
            self.session_switched(sid)
            if self._chat_screen:
                self._chat_screen.update_sessions(self.session_mgr.get_sessions())
                self._chat_screen.clear_messages()
                self._chat_screen.set_current_session(f"@{user}")
        elif cmd == "/list":
            asyncio.create_task(self.client.send({"type": MSG_TYPE_LIST_GROUPS}))
        elif cmd == "/online":
            asyncio.create_task(self.client.send({"type": MSG_TYPE_GET_ONLINE}))
        elif cmd == "/switch" and len(parts) > 1:
            target = parts[1]
            for s in self.session_mgr.get_sessions():
                if s.display_name == target or s.session_id == target:
                    self.session_switched(s.session_id)
                    return

    def session_switched(self, session_id: str):
        self.session_mgr.switch_to(session_id)
        s = self.session_mgr._sessions.get(session_id)
        if s is None:
            return
        if self._chat_screen:
            self._chat_screen.clear_messages()
            for cm in self.session_mgr.get_messages(session_id):
                self._chat_screen.add_message(cm.from_user, cm.content, cm.msg_type)
            self._chat_screen.set_current_session(s.display_name)
            self._chat_screen.mark_unread(session_id, 0)
            self._chat_screen.update_sessions(self.session_mgr.get_sessions())

    def action_show_help(self):
        self.message_submitted("/help")

    def action_focus_input(self):
        if self._chat_screen:
            try:
                self._chat_screen.query_one("#msg-input").focus()
            except Exception:
                pass


def main():
    app = ChatApp()
    app.run()


if __name__ == "__main__":
    main()
