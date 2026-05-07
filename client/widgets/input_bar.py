from textual.widgets import Input
from textual.containers import Horizontal
from textual.app import ComposeResult


class InputBar(Horizontal):
    def compose(self) -> ComposeResult:
        yield Input(placeholder="输入消息，Enter 发送，/help 查看命令", id="msg-input")

    def on_input_submitted(self, event: Input.Submitted):
        text = event.value.strip()
        if text:
            self.app.message_submitted(text)
        self.query_one("#msg-input", Input).value = ""
