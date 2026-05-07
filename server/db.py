import aiosqlite
import server.config as _config

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at REAL NOT NULL DEFAULT (unixepoch())
);

CREATE TABLE IF NOT EXISTS groups_table (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    owner_id INTEGER NOT NULL,
    created_at REAL NOT NULL DEFAULT (unixepoch()),
    FOREIGN KEY (owner_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS group_members (
    group_id TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    joined_at REAL NOT NULL DEFAULT (unixepoch()),
    PRIMARY KEY (group_id, user_id),
    FOREIGN KEY (group_id) REFERENCES groups_table(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    from_user_id INTEGER NOT NULL,
    to_group_id TEXT,
    to_user_id INTEGER,
    content TEXT NOT NULL,
    msg_type TEXT NOT NULL DEFAULT 'text',
    ts REAL NOT NULL DEFAULT (unixepoch()),
    FOREIGN KEY (from_user_id) REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_messages_group_ts ON messages(to_group_id, ts);
CREATE INDEX IF NOT EXISTS idx_messages_private_ts ON messages(to_user_id, ts);
CREATE INDEX IF NOT EXISTS idx_messages_private_from ON messages(from_user_id, to_user_id, ts);
"""

_db: aiosqlite.Connection | None = None


async def get_db() -> aiosqlite.Connection:
    global _db
    if _db is None:
        _db = await aiosqlite.connect(_config.DB_PATH)
        _db.row_factory = aiosqlite.Row
        await _db.executescript(_SCHEMA)
        await _db.commit()
        await _db.execute("PRAGMA journal_mode=WAL")
        await _db.execute("PRAGMA foreign_keys=ON")
    return _db


async def close_db():
    global _db
    if _db is not None:
        await _db.close()
        _db = None
