import asyncio
import logging
import time
from common.protocol import serialize
from common.constants import MSG_TYPE_PING, MSG_TYPE_PONG

logger = logging.getLogger("chat.heartbeat")


class HeartbeatMonitor:
    def __init__(self, conn_mgr, auth_mgr, interval: int = 30, timeout: int = 10):
        self._conn = conn_mgr
        self._auth = auth_mgr
        self._interval = interval
        self._timeout = timeout
        self._last_pong: dict[int, float] = {}
        self._running = False
        self._task: asyncio.Task | None = None

    async def start(self):
        self._running = True
        self._task = asyncio.create_task(self._loop())

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()

    def record_pong(self, user_id: int):
        self._last_pong[user_id] = time.time()

    async def _loop(self):
        while self._running:
            await asyncio.sleep(self._interval)
            now = time.time()
            ping_body = serialize({"type": MSG_TYPE_PING})
            dead = []
            for uid in self._conn.get_online_user_ids():
                writer = self._conn._writers.get(uid)
                if writer is None:
                    continue
                try:
                    writer.write(ping_body)
                    await writer.drain()
                    last = self._last_pong.get(uid, 0)
                    if now - last > self._interval + self._timeout + 5 and last > 0:
                        dead.append(uid)
                except Exception:
                    dead.append(uid)
            for uid in set(dead):
                username = self._auth.get_username(uid)
                if username:
                    token = self._auth.get_token(uid)
                    if token:
                        await self._auth.logout(token)
                    self._conn._writers.pop(uid, None)
                    logger.info(f"Heartbeat timeout: {username}")
