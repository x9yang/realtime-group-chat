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
async def auth(setup_db):
    db = await get_db()
    return AuthManager(db)


@pytest.fixture
async def router_and_auth(setup_db):
    db = await get_db()
    auth = AuthManager(db)
    groups = GroupManager(db)
    conn_mgr = ConnectionManager(None, auth)
    router = MessageRouter(db, auth, groups, conn_mgr)
    return router, auth, groups, conn_mgr


class TestIntegration:
    @pytest.mark.asyncio
    async def test_full_flow_register_login_chat(self, router_and_auth):
        """Register 2 users, login both, create group, join group,
        send message, verify delivery to both members."""
        router, auth, groups, conn_mgr = router_and_auth

        # Register two users
        ok1, _ = await auth.register("alice", "pass1")
        ok2, _ = await auth.register("bob", "pass2")
        assert ok1 and ok2

        # Login both
        ok, token_a = await auth.login("alice", "pass1")
        assert ok
        ok, token_b = await auth.login("bob", "pass2")
        assert ok
        uid_a = auth.get_user_id(token_a)
        uid_b = auth.get_user_id(token_b)

        # Alice creates a group
        gid = await groups.create_group("TestGroup", uid_a)
        assert gid is not None

        # Bob joins
        ok = await groups.join_group(gid, uid_b)
        assert ok

        # Verify membership
        members = await groups.get_members(gid)
        assert uid_a in members
        assert uid_b in members

        # Alice sends a group message
        results = await router.dispatch({
            "type": "SEND_MSG", "to_group": gid,
            "content": "Hello Bob!", "msg_type": "text",
        }, uid_a)

        # Results should deliver to both alice (echo) and bob
        targets = [r[0] for r in results]
        assert uid_a in targets
        assert uid_b in targets

        # Verify message content delivered to both
        for uid, msg in results:
            if msg["type"] == "NEW_MSG":
                assert msg["content"] == "Hello Bob!"
                assert msg["from_user"] == "alice"
                assert msg["to_group"] == gid
                assert msg["msg_type"] == "text"
                assert "msg_id" in msg
                assert "ts" in msg

    @pytest.mark.asyncio
    async def test_private_chat(self, router_and_auth):
        """Register 2 users, send private message, verify delivery to
        both sender (echo) and receiver."""
        router, auth, groups, conn_mgr = router_and_auth

        await auth.register("alice", "pass1")
        await auth.register("bob", "pass2")
        _, token_a = await auth.login("alice", "pass1")
        _, token_b = await auth.login("bob", "pass2")
        uid_a = auth.get_user_id(token_a)
        uid_b = auth.get_user_id(token_b)

        results = await router.dispatch({
            "type": "SEND_MSG", "to_user": "bob",
            "content": "Hi Bob!", "msg_type": "text",
        }, uid_a)

        targets = [r[0] for r in results]
        # Sender gets echo, receiver gets message
        assert uid_a in targets
        assert uid_b in targets

        # Verify message content for both sender and receiver
        for uid, msg in results:
            if msg["type"] == "NEW_MSG":
                assert msg["content"] == "Hi Bob!"
                assert msg["from_user"] == "alice"
                assert msg["msg_type"] == "text"
                if uid == uid_b:
                    assert msg.get("to_user") == "bob"

    @pytest.mark.asyncio
    async def test_history_retrieval(self, router_and_auth):
        """Send 2 group messages, then retrieve history,
        verify both messages present."""
        router, auth, groups, conn_mgr = router_and_auth

        await auth.register("alice", "pass1")
        _, token = await auth.login("alice", "pass1")
        uid = auth.get_user_id(token)

        gid = await groups.create_group("Test", uid)

        # Send two group messages
        await router.dispatch({
            "type": "SEND_MSG", "to_group": gid,
            "content": "msg1", "msg_type": "text",
        }, uid)
        await router.dispatch({
            "type": "SEND_MSG", "to_group": gid,
            "content": "msg2", "msg_type": "text",
        }, uid)

        # Retrieve history
        results = await router.dispatch({
            "type": "GET_HISTORY", "session_id": gid,
            "session_type": "group",
            "before_ts": time.time() + 1,
            "limit": 50,
        }, uid)

        assert len(results) == 1
        history_msg = results[0][1]
        assert history_msg["type"] == "HISTORY"
        assert history_msg["session_id"] == gid
        assert len(history_msg["messages"]) == 2
        assert history_msg["messages"][0]["content"] == "msg1"
        assert history_msg["messages"][1]["content"] == "msg2"
        # Verify each message has required fields
        for m in history_msg["messages"]:
            assert "msg_id" in m
            assert "from_user" in m
            assert "content" in m
            assert "msg_type" in m
            assert "ts" in m

    @pytest.mark.asyncio
    async def test_protocol_error_handling(self, router_and_auth):
        """Test missing type field, unknown type, missing required fields,
        unauthenticated access -- all return ERROR."""
        router, auth, groups, conn_mgr = router_and_auth

        await auth.register("alice", "pass1")
        _, token = await auth.login("alice", "pass1")
        uid = auth.get_user_id(token)

        # 1. Missing type field
        results = await router.dispatch({"foo": "bar"}, uid)
        assert results[0][1]["type"] == "ERROR"
        assert "MISSING_TYPE" in results[0][1]["code"]

        # 2. Unknown type
        results = await router.dispatch({"type": "UNKNOWN_XYZ"}, uid)
        assert results[0][1]["type"] == "ERROR"
        assert "UNKNOWN_TYPE" in results[0][1]["code"]

        # 3. Missing required fields -- SEND_MSG without to_group/to_user
        results = await router.dispatch({
            "type": "SEND_MSG", "content": "hi", "msg_type": "text",
        }, uid)
        assert results[0][1]["type"] == "ERROR"

        # 4. Unauthenticated access -- SEND_MSG with uid=None
        results = await router.dispatch({
            "type": "SEND_MSG", "to_group": "g1",
            "content": "hi", "msg_type": "text",
        }, None)
        assert results[0][1]["type"] == "ERROR"
        assert "AUTH_ERROR" in results[0][1]["code"]

        # 4b. Unauthenticated access -- CREATE_GROUP with uid=None
        results = await router.dispatch({
            "type": "CREATE_GROUP", "group_name": "Test",
        }, None)
        assert results[0][1]["type"] == "ERROR"
        assert "AUTH_ERROR" in results[0][1]["code"]

    @pytest.mark.asyncio
    async def test_concurrent_messages(self, router_and_auth):
        """Send 20 messages concurrently, verify all delivered."""
        router, auth, groups, conn_mgr = router_and_auth

        await auth.register("alice", "pass1")
        _, token = await auth.login("alice", "pass1")
        uid = auth.get_user_id(token)
        gid = await groups.create_group("Test", uid)

        async def send_msg(i):
            return await router.dispatch({
                "type": "SEND_MSG", "to_group": gid,
                "content": f"msg{i}", "msg_type": "text",
            }, uid)

        tasks = [send_msg(i) for i in range(20)]
        results_list = await asyncio.gather(*tasks)

        for i, results in enumerate(results_list):
            assert len(results) >= 1
            assert results[0][1]["type"] == "NEW_MSG"
            assert results[0][1]["content"] == f"msg{i}"

    @pytest.mark.asyncio
    async def test_image_message_type(self, router_and_auth):
        """Send image_base64 message, verify msg_type preserved."""
        router, auth, groups, conn_mgr = router_and_auth

        await auth.register("alice", "pass1")
        _, token = await auth.login("alice", "pass1")
        uid = auth.get_user_id(token)
        gid = await groups.create_group("Test", uid)

        image_data = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
        results = await router.dispatch({
            "type": "SEND_MSG", "to_group": gid,
            "content": image_data, "msg_type": "image_base64",
        }, uid)

        for uid, msg in results:
            if msg["type"] == "NEW_MSG":
                assert msg["msg_type"] == "image_base64"
                assert msg["content"] == image_data

    @pytest.mark.asyncio
    async def test_user_status_on_login_logout(self, router_and_auth):
        """Verify USER_STATUS broadcast on login."""
        router, auth, groups, conn_mgr = router_and_auth

        await auth.register("alice", "pass1")

        # Login should produce USER_STATUS broadcast (online=True)
        login_results = await router.dispatch({
            "type": "LOGIN", "username": "alice", "password": "pass1",
        }, None)

        # Extract token from LOGIN_RESULT (user is now online via router)
        token = None
        for target, msg in login_results:
            if msg["type"] == "LOGIN_RESULT":
                assert msg["ok"] is True
                token = msg["token"]
            if msg["type"] == "USER_STATUS":
                assert msg["username"] == "alice"
                assert msg["online"] is True
                status_found = True
        assert status_found, "USER_STATUS broadcast not found on login"
        assert token is not None, "LOGIN_RESULT not found"

        uid = auth.get_user_id(token)

        # Logout should produce USER_STATUS broadcast (online=False)
        logout_results = await router.dispatch({
            "type": "LOGOUT",
        }, uid)

        status_found = False
        for target, msg in logout_results:
            if msg["type"] == "USER_STATUS":
                assert msg["username"] == "alice"
                assert msg["online"] is False
                status_found = True
        assert status_found, "USER_STATUS broadcast not found on logout"

    @pytest.mark.asyncio
    async def test_get_online_users(self, router_and_auth):
        """Verify online users list."""
        router, auth, groups, conn_mgr = router_and_auth

        await auth.register("alice", "pass1")
        await auth.register("bob", "pass2")
        await auth.register("charlie", "pass3")

        # Login alice and bob
        _, token_a = await auth.login("alice", "pass1")
        _, token_b = await auth.login("bob", "pass2")
        uid_a = auth.get_user_id(token_a)
        uid_b = auth.get_user_id(token_b)

        # Get online users from alice's perspective
        results = await router.dispatch({
            "type": "GET_ONLINE",
        }, uid_a)

        assert len(results) == 1
        online_msg = results[0][1]
        assert online_msg["type"] == "ONLINE_USERS"
        assert "users" in online_msg
        assert "alice" in online_msg["users"]
        assert "bob" in online_msg["users"]
        assert "charlie" not in online_msg["users"]

        # Alice logs out
        await auth.logout(token_a)

        # Check from bob's perspective, alice no longer online
        results = await router.dispatch({
            "type": "GET_ONLINE",
        }, uid_b)

        online_msg = results[0][1]
        assert "alice" not in online_msg["users"]
        assert "bob" in online_msg["users"]
