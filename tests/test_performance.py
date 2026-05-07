import asyncio
import time
import pytest
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server.db import get_db, close_db
from server.auth import AuthManager
from server.group import GroupManager
from server.router import MessageRouter
from server.connection import ConnectionManager


@pytest.fixture(autouse=True)
async def setup_db():
    import server.config as cfg
    import server.db as db_mod
    cfg.DB_PATH = ":memory:"
    db_mod._db = None
    db = await get_db()
    yield
    await close_db()


@pytest.fixture
async def router_and_auth(setup_db):
    db = await get_db()
    auth = AuthManager(db)
    groups = GroupManager(db)
    conn_mgr = ConnectionManager(None, auth)
    router = MessageRouter(db, auth, groups, conn_mgr)
    return router, auth, groups, conn_mgr


class TestPerformance:
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_message_latency(self, router_and_auth):
        """Send 100 messages, verify avg latency < 500ms."""
        router, auth, groups, conn_mgr = router_and_auth

        await auth.register("alice", "pass1")
        _, token = await auth.login("alice", "pass1")
        uid = auth.get_user_id(token)
        gid = await groups.create_group("PerfGroup", uid)

        latencies = []
        for i in range(100):
            start = time.perf_counter()
            results = await router.dispatch({
                "type": "SEND_MSG", "to_group": gid,
                "content": f"perf_msg_{i}", "msg_type": "text",
            }, uid)
            elapsed = time.perf_counter() - start
            latencies.append(elapsed)
            # Verify message was delivered
            assert len(results) >= 1
            assert results[0][1]["type"] == "NEW_MSG"

        avg_latency = sum(latencies) / len(latencies) * 1000  # convert to ms
        max_latency = max(latencies) * 1000

        print(f"\n  [Message Latency] avg={avg_latency:.2f}ms, max={max_latency:.2f}ms, count={len(latencies)}")
        assert avg_latency < 500, f"Average latency {avg_latency:.2f}ms exceeds 500ms threshold"

    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_many_connections_login(self, router_and_auth):
        """Register + login 50 users concurrently, verify all succeed."""
        router, auth, groups, conn_mgr = router_and_auth
        NUM_USERS = 50

        # Register all users sequentially (SQLite requires single writer)
        for i in range(NUM_USERS):
            ok, err = await auth.register(f"user_{i}", f"pass_{i}")
            assert ok, f"Register failed for user_{i}: {err}"

        # Login all users concurrently
        async def login_user(i):
            ok, token = await auth.login(f"user_{i}", f"pass_{i}")
            return i, ok, token

        tasks = [login_user(i) for i in range(NUM_USERS)]
        results = await asyncio.gather(*tasks)

        success_count = 0
        for i, ok, token in results:
            if ok and token is not None and len(token) == 64:
                success_count += 1
            else:
                print(f"\n    Login failed for user_{i}: ok={ok}, token={token}")

        print(f"\n  [Many Connections] {success_count}/{NUM_USERS} users logged in successfully")
        assert success_count == NUM_USERS, f"Only {success_count}/{NUM_USERS} logins succeeded"

        # Verify all users are online
        online = auth.get_online_users()
        assert len(online) == NUM_USERS

    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_group_broadcast_scaling(self, router_and_auth):
        """Create group with 20 members, broadcast message,
        verify all 20 receive it, latency < 500ms."""
        router, auth, groups, conn_mgr = router_and_auth
        NUM_MEMBERS = 20

        # Register and login all members
        uids = []
        tokens = []
        for i in range(NUM_MEMBERS):
            await auth.register(f"member_{i}", f"pass_{i}")
            _, token = await auth.login(f"member_{i}", f"pass_{i}")
            uid = auth.get_user_id(token)
            uids.append(uid)
            tokens.append(token)

        # First member creates a group
        gid = await groups.create_group("BigGroup", uids[0])

        # All other members join the group
        for uid in uids[1:]:
            ok = await groups.join_group(gid, uid)
            assert ok, f"Failed to join group for uid={uid}"

        # Verify all members are in the group
        members = await groups.get_members(gid)
        assert len(members) == NUM_MEMBERS

        # Broadcast a message from member 0 and measure latency
        start = time.perf_counter()
        results = await router.dispatch({
            "type": "SEND_MSG", "to_group": gid,
            "content": "Broadcast message!", "msg_type": "text",
        }, uids[0])
        elapsed = time.perf_counter() - start
        latency_ms = elapsed * 1000

        # Verify all 20 members received the message
        delivered_uids = set()
        for target, msg in results:
            if msg["type"] == "NEW_MSG" and target in uids:
                delivered_uids.add(target)
                assert msg["content"] == "Broadcast message!"
                assert msg["to_group"] == gid

        # All NUM_MEMBERS should have received the message (including sender echo)
        assert len(delivered_uids) == NUM_MEMBERS, (
            f"Only {len(delivered_uids)}/{NUM_MEMBERS} members received the broadcast"
        )

        print(f"\n  [Group Broadcast] {NUM_MEMBERS} members, latency={latency_ms:.2f}ms")
        assert latency_ms < 500, f"Broadcast latency {latency_ms:.2f}ms exceeds 500ms threshold"
