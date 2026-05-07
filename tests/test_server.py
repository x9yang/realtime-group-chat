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
