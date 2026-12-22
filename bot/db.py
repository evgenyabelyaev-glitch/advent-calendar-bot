from __future__ import annotations

import logging
from typing import Any

import asyncpg

logger = logging.getLogger(__name__)


class Database:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self.pool: asyncpg.Pool | None = None

    async def init(self) -> None:
        await self.connect()

    async def connect(self) -> None:
        if self.pool is None:
            self.pool = await asyncpg.create_pool(dsn=self._dsn, min_size=1, max_size=5)
            await self.init_schema()

    async def close(self) -> None:
        if self.pool is not None:
            await self.pool.close()
            self.pool = None

    def _require_pool(self) -> asyncpg.Pool:
        if self.pool is None:
            raise RuntimeError("Database pool is not initialized")
        return self.pool

    async def init_schema(self) -> None:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id BIGINT PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    status TEXT NOT NULL DEFAULT 'pending',
                    points INTEGER NOT NULL DEFAULT 0,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS claims (
                    id BIGSERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    day INTEGER NOT NULL,
                    points INTEGER NOT NULL DEFAULT 1,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS redemptions (
                    id BIGSERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    reward_code TEXT NOT NULL,
                    cost INTEGER NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reminders (
                    id BIGSERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    enabled BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )

    async def upsert_user_and_get_status(
        self,
        user_id: int,
        username: str | None,
        full_name: str | None,
        default_status: str = "pending",
    ) -> str:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO users (user_id, username, full_name, status, points)
                VALUES ($1, $2, $3, $4, 0)
                ON CONFLICT (user_id) DO UPDATE
                    SET username = COALESCE(EXCLUDED.username, users.username),
                        full_name = COALESCE(EXCLUDED.full_name, users.full_name)
                RETURNING status
                """,
                user_id,
                username,
                full_name,
                default_status,
            )
            return str(row["status"]) if row else default_status

    async def get_user_status(self, user_id: int) -> str | None:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT status FROM users WHERE user_id = $1", user_id)
            return str(row["status"]) if row else None

    async def set_user_status(self, user_id: int, status: str) -> None:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO users (user_id, status, points)
                VALUES ($1, $2, 0)
                ON CONFLICT (user_id) DO UPDATE SET status = EXCLUDED.status
                """,
                user_id,
                status,
            )

    async def get_user_ids(self, statuses: tuple[str, ...] = ("approved",)) -> list[int]:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT user_id FROM users WHERE status = ANY($1::text[]) ORDER BY user_id",
                list(statuses),
            )
            return [int(r["user_id"]) for r in rows]

    async def get_user_points(self, user_id: int) -> int:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT points FROM users WHERE user_id = $1", user_id)
            return int(row["points"]) if row and row["points"] is not None else 0

    async def adjust_user_points(self, user_id: int, delta: int) -> int | None:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE users
                SET points = GREATEST(0, points + $2)
                WHERE user_id = $1
                RETURNING points
                """,
                user_id,
                delta,
            )
            return int(row["points"]) if row else None

    async def set_user_points(self, user_id: int, value: int) -> int | None:
        pool = self._require_pool()
        safe_value = max(0, int(value))
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE users
                SET points = $2
                WHERE user_id = $1
                RETURNING points
                """,
                user_id,
                safe_value,
            )
            return int(row["points"]) if row else None

    async def count_user_redemptions(self, user_id: int, reward_code: str) -> int:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            val = await conn.fetchval(
                "SELECT COUNT(*) FROM redemptions WHERE user_id = $1 AND reward_code = $2",
                user_id,
                reward_code,
            )
            return int(val or 0)

    async def get_user_redemptions(self, user_id: int) -> list[dict[str, Any]]:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT reward_code, cost, created_at
                FROM redemptions
                WHERE user_id = $1
                ORDER BY created_at DESC NULLS LAST, id DESC
                """,
                user_id,
            )
            return [dict(r) for r in rows]

    async def redeem_reward(
        self,
        user_id: int,
        reward_code: str,
        cost: int,
        limit_per_user: int = 1,
    ) -> dict[str, Any]:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                user_row = await conn.fetchrow(
                    "SELECT points FROM users WHERE user_id = $1 FOR UPDATE",
                    user_id,
                )
                if not user_row:
                    return {"status": "user_not_found"}

                current_points = int(user_row["points"] or 0)
                if current_points < cost:
                    return {"status": "insufficient_funds"}

                if limit_per_user > 0:
                    bought = await conn.fetchval(
                        "SELECT COUNT(*) FROM redemptions WHERE user_id = $1 AND reward_code = $2",
                        user_id,
                        reward_code,
                    )
                    if int(bought or 0) >= limit_per_user:
                        return {"status": "limit_reached"}

                new_points = current_points - cost
                await conn.execute(
                    "UPDATE users SET points = $1 WHERE user_id = $2",
                    new_points,
                    user_id,
                )
                await conn.execute(
                    """
                    INSERT INTO redemptions (user_id, reward_code, cost)
                    VALUES ($1, $2, $3)
                    """,
                    user_id,
                    reward_code,
                    cost,
                )
                return {"status": "ok", "new_points": new_points}
