from textual.widgets import ListView, ListItem, Label
from textual.containers import Vertical


class SessionItem(ListItem):
    def __init__(self, session_id: str, session_type: str, display_name: str, unread: int = 0):
        prefix = "#" if session_type == "group" else "@"
        label = f"{prefix} {display_name}"
        if unread > 0:
            label += f" ({unread})"
        super().__init__(Label(label))
        self.session_id = session_id
        self.session_type = session_type
        self.display_name = display_name
        self.unread = unread


class SessionList(Vertical):
    def compose(self):
        yield ListView(id="session-list-view")

    def update_sessions(self, sessions):
        lv = self.query_one("#session-list-view", ListView)
        lv.clear()
        for s in sessions:
            item = SessionItem(s.session_id, s.session_type, s.display_name, s.unread_count)
            lv.append(item)

    def mark_unread(self, session_id: str, count: int):
        lv = self.query_one("#session-list-view", ListView)
        for child in lv.children:
            if isinstance(child, SessionItem) and child.session_id == session_id:
                prefix = "#" if child.session_type == "group" else "@"
                label = f"{prefix} {child.display_name}"
                if count > 0:
                    label += f" ({count})"
                child.query_one(Label).update(label)
                break
