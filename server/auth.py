import secrets
import bcrypt
import aiosqlite


class AuthManager:
    def __init__(self, db: aiosqlite.Connection):
        self._db = db
        self._online: dict[int, dict] = {}
        self._token_to_id: dict[str, int] = {}

    async def register(self, username: str, password: str) -> tuple[bool, str | None]:
        try:
            pwd_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
            await self._db.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, pwd_hash),
            )
            await self._db.commit()
            return True, None
        except aiosqlite.IntegrityError:
            return False, "Username already exists"

    async def login(self, username: str, password: str) -> tuple[bool, str | None]:
        if self.is_online(username):
            return False, "User already online"

        cursor = await self._db.execute(
            "SELECT id, password_hash FROM users WHERE username = ?", (username,)
        )
        row = await cursor.fetchone()
        if row is None:
            return False, "Invalid username or password"

        user_id, pwd_hash = row["id"], row["password_hash"]
        if not bcrypt.checkpw(password.encode(), pwd_hash.encode()):
            return False, "Invalid username or password"

        token = secrets.token_hex(32)
        self._online[user_id] = {"username": username, "token": token}
        self._token_to_id[token] = user_id
        return True, token

    async def logout(self, token: str):
        user_id = self._token_to_id.pop(token, None)
        if user_id is not None:
            self._online.pop(user_id, None)

    def get_user_id(self, token: str) -> int | None:
        return self._token_to_id.get(token)

    def get_username(self, user_id: int) -> str | None:
        info = self._online.get(user_id)
        return info["username"] if info else None

    def get_token(self, user_id: int) -> str | None:
        info = self._online.get(user_id)
        return info["token"] if info else None

    def is_online(self, username: str) -> bool:
        return any(info["username"] == username for info in self._online.values())

    def get_online_users(self) -> list[str]:
        return [info["username"] for info in self._online.values()]

    def get_online_user_ids(self) -> list[int]:
        return list(self._online.keys())
