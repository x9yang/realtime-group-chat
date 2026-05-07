import uuid
import time
import aiosqlite


class GroupManager:
    def __init__(self, db: aiosqlite.Connection):
        self._db = db

    async def create_group(self, name: str, owner_id: int) -> str:
        group_id = uuid.uuid4().hex[:12]
        now = time.time()
        await self._db.execute(
            "INSERT INTO groups_table (id, name, owner_id, created_at) VALUES (?, ?, ?, ?)",
            (group_id, name, owner_id, now),
        )
        await self._db.execute(
            "INSERT INTO group_members (group_id, user_id, joined_at) VALUES (?, ?, ?)",
            (group_id, owner_id, now),
        )
        await self._db.commit()
        return group_id

    async def join_group(self, group_id: str, user_id: int) -> bool:
        try:
            await self._db.execute(
                "INSERT INTO group_members (group_id, user_id) VALUES (?, ?)",
                (group_id, user_id),
            )
            await self._db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

    async def leave_group(self, group_id: str, user_id: int) -> bool:
        cursor = await self._db.execute(
            "DELETE FROM group_members WHERE group_id = ? AND user_id = ?",
            (group_id, user_id),
        )
        await self._db.commit()
        return cursor.rowcount > 0

    async def list_groups(self) -> list[dict]:
        cursor = await self._db.execute(
            "SELECT id, name, owner_id, created_at FROM groups_table ORDER BY created_at"
        )
        rows = await cursor.fetchall()
        return [{"group_id": r["id"], "name": r["name"], "owner_id": r["owner_id"]} for r in rows]

    async def get_group_info(self, group_id: str) -> dict | None:
        cursor = await self._db.execute(
            "SELECT id, name, owner_id, created_at FROM groups_table WHERE id = ?",
            (group_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        members = await self.get_members(group_id)
        return {
            "group_id": row["id"],
            "group_name": row["name"],
            "owner": row["owner_id"],
            "members": members,
            "created_at": row["created_at"],
        }

    async def get_members(self, group_id: str) -> list[int]:
        cursor = await self._db.execute(
            "SELECT user_id FROM group_members WHERE group_id = ?", (group_id,)
        )
        rows = await cursor.fetchall()
        return [r["user_id"] for r in rows]

    async def get_user_groups(self, user_id: int) -> list[str]:
        cursor = await self._db.execute(
            "SELECT group_id FROM group_members WHERE user_id = ?", (user_id,)
        )
        rows = await cursor.fetchall()
        return [r["group_id"] for r in rows]
