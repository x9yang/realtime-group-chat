import asyncio
import logging
from common.protocol import serialize, deserialize
from common.constants import MSG_TYPE_PING, MSG_TYPE_PONG, MSG_TYPE_USER_STATUS

logger = logging.getLogger("chat.connection")


class ConnectionManager:
    def __init__(self, router, auth_mgr):
        self._router = router
        self._auth = auth_mgr
        self._writers: dict[int, asyncio.StreamWriter] = {}
        self._unauth_writers: dict[int, asyncio.StreamWriter] = {}
        self._next_anon_id = 0
        self._server: asyncio.Server | None = None

    async def start(self, host: str, port: int):
        self._server = await asyncio.start_server(self._handle_client, host, port)
        logger.info(f"Server listening on {host}:{port}")

    async def stop(self):
        if self._server:
            self._server.close()
            await self._server.wait_closed()
        for w in list(self._writers.values()):
            w.close()
        for w in list(self._unauth_writers.values()):
            w.close()

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        addr = writer.get_extra_info("peername")
        anon_id = self._next_anon_id
        self._next_anon_id += 1
        self._unauth_writers[anon_id] = writer
        logger.info(f"New connection from {addr} (anon_id={anon_id})")
        buffer = b""
        try:
            while True:
                data = await reader.read(4096)
                if not data:
                    break
                buffer += data
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    line += b"\n"
                    msg = deserialize(line)
                    if msg is None:
                        err = serialize({"type": "ERROR", "code": "PARSE_ERROR", "message": "invalid json"})
                        writer.write(err)
                        await writer.drain()
                        continue
                    token = msg.get("token")
                    uid = self._auth.get_user_id(token) if token else None
                    results = await self._router.dispatch(msg, uid)
                    for target, resp in results:
                        await self._deliver(target, resp, writer)
                    if msg["type"] == "LOGIN":
                        for target, resp in results:
                            if target is None and resp.get("type") == "LOGIN_RESULT" and resp.get("ok"):
                                new_uid = self._auth.get_user_id(resp["token"])
                                self._writers[new_uid] = writer
                                self._unauth_writers.pop(anon_id, None)
                                anon_id = new_uid
                    # PONG handled by router._handle_pong, no special case needed
        except (ConnectionResetError, asyncio.IncompleteReadError, BrokenPipeError):
            logger.info(f"Connection lost from {addr}")
        finally:
            self._cleanup(anon_id, addr)

    async def _deliver(self, target, msg: dict, writer=None):
        if target is None:
            if writer is not None:
                try:
                    writer.write(serialize(msg))
                    await writer.drain()
                except Exception:
                    pass
            return
        if target == "*":
            for uid in self._writers:
                await self.send_to_user(uid, msg)
            return
        w = self._writers.get(target)
        if w is not None:
            try:
                w.write(serialize(msg))
                await w.drain()
            except Exception:
                pass

    async def send_to_user(self, user_id: int, msg: dict):
        writer = self._writers.get(user_id)
        if writer is not None:
            try:
                writer.write(serialize(msg))
                await writer.drain()
            except Exception:
                pass

    async def broadcast_to_group(self, member_ids: list[int], msg: dict, exclude_user: int = None):
        for uid in member_ids:
            if uid != exclude_user:
                await self.send_to_user(uid, msg)

    def get_writer(self, user_id: int):
        return self._writers.get(user_id)

    def remove_writer(self, user_id: int):
        return self._writers.pop(user_id, None)

    def get_online_user_ids(self) -> list[int]:
        return list(self._writers.keys())

    def _cleanup(self, anon_id, addr):
        writer = self._unauth_writers.pop(anon_id, None)
        if writer:
            writer.close()
            return
        writer = self._writers.pop(anon_id, None)
        if writer:
            writer.close()
            username = self._auth.get_username(anon_id)
            if username:
                logger.info(f"User {username} disconnected from {addr}")
