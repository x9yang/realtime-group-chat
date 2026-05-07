import asyncio
import logging
from common.protocol import serialize, deserialize
from client.config import SERVER_HOST, SERVER_PORT, RECONNECT_BASE_DELAY, RECONNECT_MAX_DELAY, RECONNECT_MAX_ATTEMPTS

logger = logging.getLogger("chat.client.network")


class ChatClient:
    def __init__(self):
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._callbacks: dict[str, list] = {}
        self._running = False
        self._token: str | None = None
        self._username: str | None = None
        self._buffer = b""

    @property
    def token(self) -> str | None:
        return self._token

    @property
    def username(self) -> str | None:
        return self._username

    @username.setter
    def username(self, value: str):
        self._username = value

    def on(self, msg_type: str, callback):
        if msg_type not in self._callbacks:
            self._callbacks[msg_type] = []
        self._callbacks[msg_type].append(callback)

    def _dispatch(self, msg: dict):
        msg_type = msg.get("type", "")
        for cb in self._callbacks.get(msg_type, []):
            cb(msg)
        for cb in self._callbacks.get("*", []):
            cb(msg)

    async def connect(self) -> bool:
        for attempt in range(RECONNECT_MAX_ATTEMPTS):
            try:
                self._reader, self._writer = await asyncio.open_connection(SERVER_HOST, SERVER_PORT)
                self._running = True
                logger.info(f"Connected to {SERVER_HOST}:{SERVER_PORT}")
                return True
            except (ConnectionRefusedError, OSError) as e:
                delay = min(RECONNECT_BASE_DELAY * (2 ** attempt), RECONNECT_MAX_DELAY)
                logger.warning(f"Connection attempt {attempt + 1} failed: {e}. Retrying in {delay}s...")
                await asyncio.sleep(delay)
        return False

    async def disconnect(self):
        self._running = False
        if self._writer:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except Exception:
                pass

    async def send(self, msg: dict):
        if self._token:
            msg["token"] = self._token
        if self._writer is None:
            return
        try:
            self._writer.write(serialize(msg))
            await self._writer.drain()
        except Exception:
            pass

    async def read_loop(self):
        while self._running:
            try:
                data = await self._reader.read(4096)
                if not data:
                    logger.warning("Server closed connection")
                    self._running = False
                    break
                self._buffer += data
                while b"\n" in self._buffer:
                    line, self._buffer = self._buffer.split(b"\n", 1)
                    line += b"\n"
                    msg = deserialize(line)
                    if msg is None:
                        continue
                    if msg.get("type") == "LOGIN_RESULT" and msg.get("ok"):
                        self._token = msg["token"]
                    self._dispatch(msg)
            except (ConnectionResetError, asyncio.IncompleteReadError, BrokenPipeError):
                logger.warning("Connection lost")
                self._running = False
                break
            except Exception as e:
                logger.exception(f"Read error: {e}")
                self._running = False
                break
        self._dispatch({"type": "__DISCONNECTED__"})

    async def reconnect(self) -> bool:
        logger.info("Attempting reconnect...")
        self._token = None
        ok = await self.connect()
        if ok:
            self._dispatch({"type": "__RECONNECTED__"})
        return ok
