from textual.widgets import RichLog
from textual.containers import Vertical


class MessageView(Vertical):
    def compose(self):
        yield RichLog(id="message-log", highlight=True, markup=True)

    def add_message(self, from_user: str, content: str, msg_type: str = "text"):
        log = self.query_one("#message-log", RichLog)
        if msg_type == "image_base64":
            log.write(f"[bold green][{from_user}][/bold green] [图片]")
        else:
            log.write(f"[bold green][{from_user}][/bold green] {content}")

    def add_system_message(self, text: str):
        log = self.query_one("#message-log", RichLog)
        log.write(f"[italic dim]{text}[/italic dim]")

    def clear(self):
        self.query_one("#message-log", RichLog).clear()
