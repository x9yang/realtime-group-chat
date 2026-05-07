from textual.widgets import Static
from textual.containers import Horizontal
from textual.app import ComposeResult


class StatusBar(Horizontal):
    def compose(self) -> ComposeResult:
        yield Static("● 已连接", id="status-indicator")
        yield Static("", id="status-online-count")
        yield Static("", id="status-current-session")

    def set_connected(self, connected: bool):
        if connected:
            self.query_one("#status-indicator", Static).update("● 已连接")
        else:
            self.query_one("#status-indicator", Static).update("○ 未连接")

    def set_online_count(self, count: int):
        self.query_one("#status-online-count", Static).update(f"在线: {count}")

    def set_current_session(self, name: str):
        self.query_one("#status-current-session", Static).update(f"当前: {name}")
