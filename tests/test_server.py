import pytest
import asyncio
from server.auth import AuthManager
from server.db import get_db, close_db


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


class TestAuthManager:
    @pytest.mark.asyncio
    async def test_register_success(self, auth):
        ok, error = await auth.register("alice", "password123")
        assert ok is True
        assert error is None

    @pytest.mark.asyncio
    async def test_register_duplicate_username(self, auth):
        await auth.register("alice", "password123")
        ok, error = await auth.register("alice", "other123")
        assert ok is False
        assert error is not None

    @pytest.mark.asyncio
    async def test_login_success(self, auth):
        await auth.register("alice", "password123")
        ok, token = await auth.login("alice", "password123")
        assert ok is True
        assert token is not None
        assert len(token) == 64

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, auth):
        await auth.register("alice", "password123")
        ok, token = await auth.login("alice", "wrong")
        assert ok is False
        assert token is not None  # error message returned on failure

    @pytest.mark.asyncio
    async def test_login_nonexistent_user(self, auth):
        ok, token = await auth.login("nobody", "123")
        assert ok is False
        assert token is not None  # error message returned on failure

    @pytest.mark.asyncio
    async def test_duplicate_login_rejected(self, auth):
        await auth.register("alice", "password123")
        ok, _ = await auth.login("alice", "password123")
        assert ok
        ok, _ = await auth.login("alice", "password123")
        assert ok is False

    @pytest.mark.asyncio
    async def test_logout(self, auth):
        await auth.register("alice", "password123")
        _, token = await auth.login("alice", "password123")
        await auth.logout(token)
        ok, _ = await auth.login("alice", "password123")
        assert ok is True

    @pytest.mark.asyncio
    async def test_get_user_id_by_token(self, auth):
        await auth.register("alice", "password123")
        _, token = await auth.login("alice", "password123")
        uid = auth.get_user_id(token)
        assert uid is not None
        assert isinstance(uid, int)

    @pytest.mark.asyncio
    async def test_is_online(self, auth):
        await auth.register("alice", "password123")
        _, token = await auth.login("alice", "password123")
        assert auth.is_online("alice") is True
        await auth.logout(token)
        assert auth.is_online("alice") is False


from server.group import GroupManager


class TestGroupManager:
    @pytest.mark.asyncio
    async def test_create_group(self, auth):
        db = await get_db()
        gm = GroupManager(db)
        await auth.register("alice", "pass")
        _, token = await auth.login("alice", "pass")
        uid = auth.get_user_id(token)
        group_id = await gm.create_group("General", uid)
        assert group_id is not None
        assert len(group_id) > 0

    @pytest.mark.asyncio
    async def test_join_and_leave_group(self, auth):
        db = await get_db()
        gm = GroupManager(db)
        await auth.register("alice", "pass")
        await auth.register("bob", "pass")
        _, token_a = await auth.login("alice", "pass")
        _, token_b = await auth.login("bob", "pass")
        uid_a = auth.get_user_id(token_a)
        uid_b = auth.get_user_id(token_b)
        group_id = await gm.create_group("Test", uid_a)
        ok = await gm.join_group(group_id, uid_b)
        assert ok is True
        members = await gm.get_members(group_id)
        assert uid_a in members
        assert uid_b in members
        ok = await gm.leave_group(group_id, uid_b)
        assert ok is True
        members = await gm.get_members(group_id)
        assert uid_b not in members

    @pytest.mark.asyncio
    async def test_list_groups(self, auth):
        db = await get_db()
        gm = GroupManager(db)
        await auth.register("alice", "pass")
        _, token = await auth.login("alice", "pass")
        uid = auth.get_user_id(token)
        await gm.create_group("G1", uid)
        await gm.create_group("G2", uid)
        groups = await gm.list_groups()
        assert len(groups) == 2

    @pytest.mark.asyncio
    async def test_get_group_info(self, auth):
        db = await get_db()
        gm = GroupManager(db)
        await auth.register("alice", "pass")
        _, token = await auth.login("alice", "pass")
        uid = auth.get_user_id(token)
        gid = await gm.create_group("Test", uid)
        info = await gm.get_group_info(gid)
        assert info is not None
        assert info["group_name"] == "Test"
        assert uid in info["members"]

    @pytest.mark.asyncio
    async def test_get_user_groups(self, auth):
        db = await get_db()
        gm = GroupManager(db)
        await auth.register("alice", "pass")
        _, token = await auth.login("alice", "pass")
        uid = auth.get_user_id(token)
        g1 = await gm.create_group("G1", uid)
        g2 = await gm.create_group("G2", uid)
        user_groups = await gm.get_user_groups(uid)
        assert g1 in user_groups
        assert g2 in user_groups
