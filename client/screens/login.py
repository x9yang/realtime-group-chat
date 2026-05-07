from textual.app import ComposeResult
from textual.screen import Screen
from textual.containers import Container, Vertical, Horizontal
from textual.widgets import Static, Input, Button, Label


class LoginScreen(Screen):
    CSS = """
    #login-container {
        align: center middle;
    }
    #login-box {
        width: 40;
        height: auto;
        border: solid green;
        padding: 1 2;
    }
    #login-title {
        content-align: center;
        text-style: bold;
        padding-bottom: 1;
    }
    #error-msg {
        color: red;
        height: 1;
    }
    Input {
        margin: 1 0;
    }
    Button {
        margin: 0 1;
    }
    """

    def compose(self) -> ComposeResult:
        with Container(id="login-container"):
            with Vertical(id="login-box"):
                yield Static("终端群聊系统", id="login-title")
                yield Label("用户名:")
                yield Input(placeholder="输入用户名", id="username")
                yield Label("密码:")
                yield Input(placeholder="输入密码", password=True, id="password")
                yield Label("", id="error-msg")
                with Horizontal():
                    yield Button("登录", id="btn-login", variant="primary")
                    yield Button("注册", id="btn-register")

    def on_button_pressed(self, event: Button.Pressed):
        username = self.query_one("#username", Input).value.strip()
        password = self.query_one("#password", Input).value.strip()
        if not username or not password:
            self.query_one("#error-msg", Label).update("用户名和密码不能为空")
            return
        self.query_one("#error-msg", Label).update("正在连接...")
        if event.button.id == "btn-login":
            self.app.login_requested(username, password)
        elif event.button.id == "btn-register":
            self.app.register_requested(username, password)

    def show_error(self, message: str):
        self.query_one("#error-msg", Label).update(message)
