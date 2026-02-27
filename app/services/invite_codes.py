from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Optional, Protocol
import random

try:
    import asyncpg
except Exception:  # pragma: no cover
    asyncpg = None  # type: ignore


@dataclass
class InviteCode:
    code: str
    status: str
    created_at: str
    used_at: Optional[str]
    used_by: Optional[str]


class BaseInviteCodesStore(Protocol):
    async def validate(self, code: str) -> bool: ...
    async def consume(self, code: str, email: str) -> bool: ...
    async def get_available(self, mode: Optional[str] = None) -> Optional[str]: ...


def generate_codes(count: int) -> List[str]:
    if count <= 0:
        return []
    pool = list(range(100000, 1000000))
    sample = random.sample(pool, min(count, len(pool)))
    return [str(code) for code in sample]


def ensure_codes_file(path: Path, count: int) -> List[str]:
    if path.exists() and path.stat().st_size > 0:
        return load_codes(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    codes = generate_codes(count)
    path.write_text("\n".join(codes) + "\n")
    return codes


def load_codes(path: Path) -> List[str]:
    if not path.exists():
        return []
    lines = [line.strip() for line in path.read_text().splitlines()]
    return [line for line in lines if line]


class InviteCodesStore:
    def __init__(self, pool: Any) -> None:
        self._pool = pool
        self._schema_mode: Optional[str] = None

    async def _resolve_schema_mode(self, conn: Any) -> str:
        if self._schema_mode:
            return self._schema_mode
        rows = await conn.fetch(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name = 'invite_codes'
            """
        )
        columns = {row["column_name"] for row in rows}
        if "used" in columns:
            self._schema_mode = "used"
        elif "status" in columns:
            self._schema_mode = "status"
        else:
            self._schema_mode = "used"
        return self._schema_mode

    async def ensure_schema(self) -> None:
        if asyncpg is None:
            return None
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS invite_codes (
                    code TEXT PRIMARY KEY,
                    used BOOLEAN NOT NULL DEFAULT FALSE,
                    used_by TEXT,
                    used_at TIMESTAMPTZ,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )

    async def seed_codes(self, codes: List[str]) -> None:
        if not codes or asyncpg is None:
            return None
        async with self._pool.acquire() as conn:
            await conn.executemany(
                "INSERT INTO invite_codes (code) VALUES ($1) ON CONFLICT DO NOTHING",
                [(code,) for code in codes],
            )

    async def validate(self, code: str) -> bool:
        if asyncpg is None:
            return False
        code = (code or "").strip()
        if not code:
            return False
        async with self._pool.acquire() as conn:
            mode = await self._resolve_schema_mode(conn)
            if mode == "used":
                row = await conn.fetchrow(
                    "SELECT used FROM invite_codes WHERE code=$1",
                    code,
                )
                if not row:
                    return False
                return not row["used"]
            row = await conn.fetchrow(
                "SELECT status FROM invite_codes WHERE code=$1",
                code,
            )
            if not row:
                return False
            return row["status"] == "unused"

    async def consume(self, code: str, email: str) -> bool:
        if asyncpg is None:
            return False
        code = (code or "").strip()
        if not code:
            return False
        async with self._pool.acquire() as conn:
            mode = await self._resolve_schema_mode(conn)
            if mode == "used":
                row = await conn.fetchrow(
                    """
                    UPDATE invite_codes
                    SET used=TRUE, used_at=NOW(), used_by=$2
                    WHERE code=$1 AND used=FALSE
                    RETURNING code
                    """,
                    code,
                    email,
                )
            else:
                row = await conn.fetchrow(
                    """
                    UPDATE invite_codes
                    SET status='used', used_at=NOW(), used_by=$2
                    WHERE code=$1 AND status='unused'
                    RETURNING code
                    """,
                    code,
                    email,
                )
            return bool(row)

    async def get_available(self, mode: Optional[str] = None) -> Optional[str]:
        if asyncpg is None:
            return None
        async with self._pool.acquire() as conn:
            schema_mode = await self._resolve_schema_mode(conn)
            pick_mode = (mode or "sequential").lower()
            order_clause = "ORDER BY created_at ASC"
            if pick_mode == "random":
                order_clause = "ORDER BY random()"
            if schema_mode == "used":
                row = await conn.fetchrow(
                    f"SELECT code FROM invite_codes WHERE used=FALSE {order_clause} LIMIT 1"
                )
            else:
                row = await conn.fetchrow(
                    f"SELECT code FROM invite_codes WHERE status='unused' {order_clause} LIMIT 1"
                )
            if not row:
                return None
            return row["code"]


class FileInviteCodesStore:
    def __init__(self, codes_path: Path, used_path: Path) -> None:
        self._codes_path = codes_path
        self._used_path = used_path

    def _load_sets(self) -> tuple[set[str], set[str]]:
        codes = set(load_codes(self._codes_path))
        used = set()
        if self._used_path.exists():
            for line in self._used_path.read_text().splitlines():
                raw = line.strip()
                if not raw:
                    continue
                used_code = raw.split(",", 1)[0].strip()
                if used_code:
                    used.add(used_code)
        return codes, used

    async def validate(self, code: str) -> bool:
        code = (code or "").strip()
        if not code:
            return False
        codes, used = self._load_sets()
        return code in codes and code not in used

    async def consume(self, code: str, email: str) -> bool:
        code = (code or "").strip()
        if not code:
            return False
        codes, used = self._load_sets()
        if code not in codes or code in used:
            return False
        self._used_path.parent.mkdir(parents=True, exist_ok=True)
        with self._used_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{code},{email}\n")
        return True

    async def get_available(self, mode: Optional[str] = None) -> Optional[str]:
        codes, used = self._load_sets()
        available = sorted(list(codes - used))
        if not available:
            return None
        pick_mode = (mode or "sequential").lower()
        if pick_mode == "random":
            return random.choice(available)
        return available[0]
