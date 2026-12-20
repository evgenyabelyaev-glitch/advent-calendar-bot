from pathlib import Path
import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL,
    username TEXT,
    points INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS claims (
    user_id INTEGER NOT NULL,
    month INTEGER NOT NULL,
    day INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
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
        Path(path).parent.mkdir(parents=True, exist_ok=True)

    async def init(self) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.executescript(SCHEMA)
            try:
                await db.execute(
                    "ALTER TABLE users ADD COLUMN status TEXT NOT NULL DEFAULT 'pending'"
                )
            except Exception:
                pass
            await db.commit()

    async def upsert_user(self, user_id: int, full_name: str, username: str | None) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT INTO users (user_id, full_name, username)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    full_name = excluded.full_name,
                    username = excluded.username,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, full_name, username),
            )
            await db.commit()

    async def get_user_status(self, user_id: int) -> str:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT status FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
            return str(row[0]) if row else "pending"

    async def set_user_status(self, user_id: int, status: str) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE users SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
                (status, user_id),
            )
            await db.commit()

    async def get_points(self, user_id: int) -> int:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT points FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
            return int(row[0]) if row else 0

    async def add_points(self, user_id: int, delta: int) -> int:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT INTO users (user_id, full_name, username, points)
                VALUES (?, '', NULL, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    points = users.points + excluded.points,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, delta),
            )
            await db.commit()
            cur = await db.execute("SELECT points FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
            return int(row[0]) if row else 0

    async def mark_submitted(self, user_id: int, month: int, day: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT INTO claims (user_id, month, day, status)
                VALUES (?, ?, ?, 'pending')
                ON CONFLICT(user_id, month, day) DO NOTHING
                """,
                (user_id, month, day),
            )
            await db.commit()

    async def approve_day(
        self, user_id: int, month: int, day: int, points: int
    ) -> tuple[bool, int]:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("BEGIN IMMEDIATE")
            cur = await db.execute(
                "SELECT status FROM claims WHERE user_id = ? AND month = ? AND day = ?",
                (user_id, month, day),
            )
            row = await cur.fetchone()
            if row and row[0] == "approved":
                cur_pts = await db.execute("SELECT points FROM users WHERE user_id = ?", (user_id,))
                pts_row = await cur_pts.fetchone()
                await db.commit()
                return False, int(pts_row[0]) if pts_row else 0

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
                """
                INSERT INTO users (user_id, full_name, username, points)
                VALUES (?, '', NULL, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    points = users.points + excluded.points,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, points),
            )
            cur_pts = await db.execute("SELECT points FROM users WHERE user_id = ?", (user_id,))
            pts_row = await cur_pts.fetchone()
            await db.commit()
            return True, int(pts_row[0]) if pts_row else 0

    async def redeem_reward(
        self, user_id: int, reward_code: str, cost: int
    ) -> tuple[bool, int]:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("BEGIN IMMEDIATE")
            cur = await db.execute("SELECT points FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
            balance = int(row[0]) if row else 0
            if balance < cost:
                await db.commit()
                return False, balance

            new_balance = balance - cost
            await db.execute(
                "UPDATE users SET points = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
                (new_balance, user_id),
            )
            await db.execute(
                "INSERT INTO redemptions (user_id, reward_code, cost) VALUES (?, ?, ?)",
                (user_id, reward_code, cost),
            )
            await db.commit()
            return True, new_balance

    async def list_user_ids(self) -> list[int]:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT user_id FROM users WHERE status = 'approved'")
            rows = await cur.fetchall()
            return [int(row[0]) for row in rows]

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
