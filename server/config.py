import os

SERVER_HOST = os.environ.get("CHAT_HOST", "0.0.0.0")
SERVER_PORT = int(os.environ.get("CHAT_PORT", "9000"))
DB_PATH = os.environ.get("CHAT_DB_PATH", "chat_server.db")
HEARTBEAT_INTERVAL = 30
HEARTBEAT_TIMEOUT = 10
LOG_LEVEL = os.environ.get("CHAT_LOG_LEVEL", "INFO")
LOG_FILE = os.environ.get("CHAT_LOG_FILE", "server.log")
