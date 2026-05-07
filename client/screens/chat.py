from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import Header
from textual.containers import Horizontal, Vertical
from client.widgets.session_list import SessionList, SessionItem
from client.widgets.message_view import MessageView
from client.widgets.input_bar import InputBar
from client.widgets.status_bar import StatusBar


class ChatScreen(Screen):
    CSS = """
    Horizontal {
        height: 1fr;
    }
    SessionList {
        width: 25%;
        border: solid blue;
        height: 1fr;
    }
    #right-panel {
        width: 75%;
        height: 1fr;
    }
    MessageView {
        height: 1fr;
        border: solid green;
    }
    InputBar {
        height: 3;
    }
    StatusBar {
        height: 1;
        dock: bottom;
    }
    StatusBar Static {
        margin: 0 2;
    }
    """

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            yield SessionList(id="session-list")
            with Vertical(id="right-panel"):
                yield MessageView(id="message-view")
                yield InputBar(id="input-bar")
        yield StatusBar(id="status-bar")

    def on_list_view_selected(self, event):
        item = event.item
        if isinstance(item, SessionItem):
            self.app.session_switched(item.session_id)

    def update_sessions(self, sessions):
        self.query_one("#session-list", SessionList).update_sessions(sessions)

    def add_message(self, from_user: str, content: str, msg_type: str = "text"):
        self.query_one("#message-view", MessageView).add_message(from_user, content, msg_type)

    def add_system_message(self, text: str):
        self.query_one("#message-view", MessageView).add_system_message(text)

    def clear_messages(self):
        self.query_one("#message-view", MessageView).clear()

    def set_connected(self, connected: bool):
        self.query_one("#status-bar", StatusBar).set_connected(connected)

    def set_online_count(self, count: int):
        self.query_one("#status-bar", StatusBar).set_online_count(count)

    def set_current_session(self, name: str):
        self.query_one("#status-bar", StatusBar).set_current_session(name)

    def mark_unread(self, session_id: str, count: int):
        self.query_one("#session-list", SessionList).mark_unread(session_id, count)
