import os
import aiosqlite


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL,
    username TEXT,
    points INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS claims (
    user_id INTEGER NOT NULL,
    month INTEGER NOT NULL,
    day INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', -- pending | approved
    points_awarded INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, month, day)
);

CREATE TABLE IF NOT EXISTS redemptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    reward_code TEXT NOT NULL,
    cost INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS reminders (
    day_key TEXT PRIMARY KEY,
    sent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class Database:
    def __init__(self, path: str) -> None:
        self.path = path

    async def init(self) -> None:
        parent = os.path.dirname(self.path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        async with aiosqlite.connect(self.path) as db:
            await db.executescript(SCHEMA)
            await db.commit()

    async def upsert_user(self, user_id: int, full_name: str, username: str | None) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT INTO users (user_id, full_name, username, points)
                VALUES (?, ?, ?, 0)
                ON CONFLICT(user_id) DO UPDATE SET
                    full_name = excluded.full_name,
                    username = excluded.username,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, full_name, username),
            )
            await db.commit()

    async def list_user_ids(self) -> list[int]:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT user_id FROM users")
            rows = await cur.fetchall()
            return [int(row[0]) for row in rows]

    async def get_points(self, user_id: int) -> int:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT points FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
            return int(row[0]) if row else 0

    async def add_points(self, user_id: int, delta: int) -> int:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE users SET points = MAX(0, points + ?), updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
                (delta, user_id),
            )
            await db.commit()
        return await self.get_points(user_id)

    async def mark_submitted(self, user_id: int, month: int, day: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT INTO claims (user_id, month, day, status, points_awarded)
                VALUES (?, ?, ?, 'pending', 0)
                ON CONFLICT(user_id, month, day) DO NOTHING
                """,
                (user_id, month, day),
            )
            await db.commit()

    async def approve_day(self, user_id: int, month: int, day: int, points: int) -> tuple[bool, int]:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "SELECT status FROM claims WHERE user_id = ? AND month = ? AND day = ?",
                (user_id, month, day),
            )
            row = await cur.fetchone()
            if row and row[0] == "approved":
                balance = await self.get_points(user_id)
                return False, balance

            await db.execute(
                """
                INSERT INTO claims (user_id, month, day, status, points_awarded)
                VALUES (?, ?, ?, 'approved', ?)
                ON CONFLICT(user_id, month, day) DO UPDATE SET
                    status = 'approved',
                    points_awarded = excluded.points_awarded
                """,
                (user_id, month, day, points),
            )
            await db.execute(
                "UPDATE users SET points = points + ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
                (points, user_id),
            )
            await db.commit()
        return True, await self.get_points(user_id)

    async def redeem_reward(self, user_id: int, reward_code: str, cost: int) -> tuple[bool, int]:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT points FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
            balance = int(row[0]) if row else 0
            if balance < cost:
                return False, balance

            await db.execute(
                "UPDATE users SET points = points - ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
                (cost, user_id),
            )
            await db.execute(
                "INSERT INTO redemptions (user_id, reward_code, cost) VALUES (?, ?, ?)",
                (user_id, reward_code, cost),
            )
            await db.commit()
        return True, balance - cost

    async def was_reminder_sent(self, day_key: str) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT 1 FROM reminders WHERE day_key = ?", (day_key,))
            return (await cur.fetchone()) is not None

    async def mark_reminder_sent(self, day_key: str) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT OR IGNORE INTO reminders (day_key) VALUES (?)",
                (day_key,),
            )
            await db.commit()
