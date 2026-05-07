import asyncio
import logging
import sys
from server.config import SERVER_HOST, SERVER_PORT, HEARTBEAT_INTERVAL, HEARTBEAT_TIMEOUT, LOG_LEVEL, LOG_FILE
from server.db import get_db, close_db
from server.auth import AuthManager
from server.group import GroupManager
from server.router import MessageRouter
from server.connection import ConnectionManager
from server.heartbeat import HeartbeatMonitor

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(LOG_FILE, encoding="utf-8")],
)
logger = logging.getLogger("chat.server")


async def main():
    logger.info("Starting chat server...")
    db = await get_db()
    auth_mgr = AuthManager(db)
    group_mgr = GroupManager(db)
    conn_mgr = ConnectionManager(None, auth_mgr)
    router = MessageRouter(db, auth_mgr, group_mgr, conn_mgr)
    conn_mgr._router = router
    heartbeat = HeartbeatMonitor(conn_mgr, auth_mgr, HEARTBEAT_INTERVAL, HEARTBEAT_TIMEOUT)
    # Wire PONG recording into router
    router._handlers["PONG"] = lambda msg, uid: heartbeat.record_pong(uid) or [(uid, {"type": "PONG"})]
    await heartbeat.start()
    try:
        await conn_mgr.start(SERVER_HOST, SERVER_PORT)
        await asyncio.Event().wait()
    except KeyboardInterrupt:
        logger.info("Shutting down...")
    finally:
        await heartbeat.stop()
        await conn_mgr.stop()
        await close_db()


if __name__ == "__main__":
    asyncio.run(main())
