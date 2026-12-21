from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import asyncpg

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id BIGINT PRIMARY KEY,
    full_name TEXT NOT NULL,
    username TEXT,
    points INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS claims (
    user_id BIGINT NOT NULL,
    month INTEGER NOT NULL,
    day INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    points_awarded INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, month, day)
);

CREATE TABLE IF NOT EXISTS redemptions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    reward_code TEXT NOT NULL,
    cost INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS reminders (
    day_key TEXT PRIMARY KEY,
    sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


def _normalize_dsn(dsn: str) -> str:
    # asyncpg не всегда корректно принимает libpq-параметры вроде channel_binding
    parts = urlsplit(dsn)
    if not parts.query:
        return dsn
    filtered = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in {"channel_binding", "sslmode"}
    ]
    new_query = urlencode(filtered)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))


class Database:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.pool: asyncpg.Pool | None = None

    async def init(self) -> None:
        clean_dsn = _normalize_dsn(self.dsn)
        self.pool = await asyncpg.create_pool(
            dsn=clean_dsn,
            ssl="require",
            min_size=1,
            max_size=5,
            statement_cache_size=0,  # безопасно для Neon pooler (transaction mode)
        )
        async with self.pool.acquire() as conn:
            await conn.execute(SCHEMA)
            await conn.execute(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'pending'"
            )

    async def close(self) -> None:
        if self.pool is not None:
            await self.pool.close()
            self.pool = None

    def _require_pool(self) -> asyncpg.Pool:
        if self.pool is None:
            raise RuntimeError("Database pool is not initialized. Call await db.init() first.")
        return self.pool

    async def upsert_user(self, user_id: int, full_name: str, username: str | None) -> None:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO users (user_id, full_name, username)
                VALUES ($1, $2, $3)
                ON CONFLICT (user_id) DO UPDATE SET
                    full_name = EXCLUDED.full_name,
                    username = EXCLUDED.username,
                    updated_at = NOW()
                """,
                user_id,
                full_name,
                username,
            )

    async def get_user_status(self, user_id: int) -> str:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT status FROM users WHERE user_id = $1", user_id)
            return str(row["status"]) if row else "pending"

    async def set_user_status(self, user_id: int, status: str) -> None:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET status = $1, updated_at = NOW() WHERE user_id = $2",
                status,
                user_id,
            )

    async def get_points(self, user_id: int) -> int:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT points FROM users WHERE user_id = $1", user_id)
            return int(row["points"]) if row else 0

    async def add_points(self, user_id: int, delta: int) -> int:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO users (user_id, full_name, username, points)
                VALUES ($1, '', NULL, $2)
                ON CONFLICT (user_id) DO UPDATE SET
                    points = users.points + EXCLUDED.points,
                    updated_at = NOW()
                RETURNING points
                """,
                user_id,
                delta,
            )
            return int(row["points"]) if row else 0

    async def mark_submitted(self, user_id: int, month: int, day: int) -> None:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO claims (user_id, month, day, status)
                VALUES ($1, $2, $3, 'pending')
                ON CONFLICT (user_id, month, day) DO NOTHING
                """,
                user_id,
                month,
                day,
            )

    async def approve_day(
        self, user_id: int, month: int, day: int, points: int
    ) -> tuple[bool, int]:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT status FROM claims WHERE user_id = $1 AND month = $2 AND day = $3",
                    user_id,
                    month,
                    day,
                )
                if row and row["status"] == "approved":
                    pts_row = await conn.fetchrow(
                        "SELECT points FROM users WHERE user_id = $1", user_id
                    )
                    return False, int(pts_row["points"]) if pts_row else 0

                await conn.execute(
                    """
                    INSERT INTO claims (user_id, month, day, status, points_awarded)
                    VALUES ($1, $2, $3, 'approved', $4)
                    ON CONFLICT (user_id, month, day) DO UPDATE SET
                        status = 'approved',
                        points_awarded = EXCLUDED.points_awarded
                    """,
                    user_id,
                    month,
                    day,
                    points,
                )
                pts_row = await conn.fetchrow(
                    """
                    INSERT INTO users (user_id, full_name, username, points)
                    VALUES ($1, '', NULL, $2)
                    ON CONFLICT (user_id) DO UPDATE SET
                        points = users.points + EXCLUDED.points,
                        updated_at = NOW()
                    RETURNING points
                    """,
                    user_id,
                    points,
                )
                return True, int(pts_row["points"]) if pts_row else 0

    async def redeem_reward(
        self, user_id: int, reward_code: str, cost: int
    ) -> tuple[bool, int]:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT points FROM users WHERE user_id = $1 FOR UPDATE", user_id
                )
                balance = int(row["points"]) if row else 0
                if balance < cost:
                    return False, balance

                new_balance = balance - cost
                await conn.execute(
                    "UPDATE users SET points = $1, updated_at = NOW() WHERE user_id = $2",
                    new_balance,
                    user_id,
                )
                await conn.execute(
                    "INSERT INTO redemptions (user_id, reward_code, cost) VALUES ($1, $2, $3)",
                    user_id,
                    reward_code,
                    cost,
                )
                return True, new_balance

    async def list_user_ids(self) -> list[int]:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT user_id FROM users WHERE status = 'approved'")
            return [int(row["user_id"]) for row in rows]

    async def was_reminder_sent(self, day_key: str) -> bool:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT 1 FROM reminders WHERE day_key = $1", day_key)
            return row is not None

    async def mark_reminder_sent(self, day_key: str) -> None:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "INSERT INTO reminders (day_key) VALUES ($1) ON CONFLICT (day_key) DO NOTHING",
                day_key,
            )
