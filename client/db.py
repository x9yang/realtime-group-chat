import sqlite3
from client.config import LOCAL_DB_PATH

_SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    msg_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    session_type TEXT NOT NULL,
    from_user TEXT NOT NULL,
    content TEXT NOT NULL,
    msg_type TEXT NOT NULL DEFAULT 'text',
    timestamp REAL NOT NULL,
    is_mine INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    session_type TEXT NOT NULL,
    display_name TEXT NOT NULL,
    unread_count INTEGER DEFAULT 0,
    last_active REAL NOT NULL DEFAULT (unixepoch())
);

CREATE INDEX IF NOT EXISTS idx_msg_session_ts ON messages(session_id, timestamp);
"""


def get_db() -> sqlite3.Connection:
    db = sqlite3.connect(LOCAL_DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript(_SCHEMA)
    db.commit()
    return db
