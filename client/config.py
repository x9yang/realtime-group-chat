import os

SERVER_HOST = os.environ.get("CHAT_HOST", "127.0.0.1")
SERVER_PORT = int(os.environ.get("CHAT_PORT", "9000"))
LOCAL_DB_PATH = os.environ.get("CHAT_LOCAL_DB", "chat_client.db")
RECONNECT_BASE_DELAY = 1
RECONNECT_MAX_DELAY = 16
RECONNECT_MAX_ATTEMPTS = 5
