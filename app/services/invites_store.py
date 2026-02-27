from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

try:
    import asyncpg
except Exception:  # pragma: no cover
    asyncpg = None  # type: ignore


@dataclass
class InviteRequest:
    id: str
    email: str
    name: str
    organization: str
    note: str
    status: str
    created_at: str
    reviewed_at: Optional[str]
    reviewed_by: Optional[str]
    invite_sent_at: Optional[str]


class BaseInvitesStore:
    async def ensure_schema(self) -> None:  # pragma: no cover
        return None

    async def create_request(self, payload: Dict[str, Any]) -> InviteRequest:  # pragma: no cover
        raise NotImplementedError

    async def list_pending(self) -> List[InviteRequest]:  # pragma: no cover
        raise NotImplementedError

    async def get_request(self, request_id: str) -> Optional[InviteRequest]:  # pragma: no cover
        raise NotImplementedError

    async def mark_status(self, request_id: str, status: str, reviewer: Optional[str]) -> Optional[InviteRequest]:
        raise NotImplementedError

    async def mark_invited(self, request_id: str, reviewer: Optional[str]) -> Optional[InviteRequest]:
        raise NotImplementedError


class InMemoryInvitesStore(BaseInvitesStore):
    def __init__(self) -> None:
        self._items: Dict[str, InviteRequest] = {}

    async def create_request(self, payload: Dict[str, Any]) -> InviteRequest:
        email = payload.get("email", "").strip().lower()
        for item in self._items.values():
            if item.email == email and item.status == "pending":
                return item
        request_id = uuid4().hex
        now = datetime.now(timezone.utc).isoformat()
        item = InviteRequest(
            id=request_id,
            email=email,
            name=payload.get("name", ""),
            organization=payload.get("organization", ""),
            note=payload.get("note", ""),
            status="pending",
            created_at=now,
            reviewed_at=None,
            reviewed_by=None,
            invite_sent_at=None,
        )
        self._items[request_id] = item
        return item

    async def list_pending(self) -> List[InviteRequest]:
        return [item for item in self._items.values() if item.status == "pending"]

    async def get_request(self, request_id: str) -> Optional[InviteRequest]:
        return self._items.get(request_id)

    async def mark_status(self, request_id: str, status: str, reviewer: Optional[str]) -> Optional[InviteRequest]:
        item = self._items.get(request_id)
        if not item:
            return None
        reviewed_at = datetime.now(timezone.utc).isoformat()
        updated = InviteRequest(
            id=item.id,
            email=item.email,
            name=item.name,
            organization=item.organization,
            note=item.note,
            status=status,
            created_at=item.created_at,
            reviewed_at=reviewed_at,
            reviewed_by=reviewer,
            invite_sent_at=item.invite_sent_at,
        )
        self._items[request_id] = updated
        return updated

    async def mark_invited(self, request_id: str, reviewer: Optional[str]) -> Optional[InviteRequest]:
        item = self._items.get(request_id)
        if not item:
            return None
        reviewed_at = datetime.now(timezone.utc).isoformat()
        updated = InviteRequest(
            id=item.id,
            email=item.email,
            name=item.name,
            organization=item.organization,
            note=item.note,
            status="approved",
            created_at=item.created_at,
            reviewed_at=reviewed_at,
            reviewed_by=reviewer,
            invite_sent_at=reviewed_at,
        )
        self._items[request_id] = updated
        return updated


class PostgresInvitesStore(BaseInvitesStore):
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
            WHERE table_name = 'invite_requests'
            """
        )
        columns = {row["column_name"] for row in rows}
        if {"full_name", "institution", "purpose"} & columns:
            self._schema_mode = "new"
        else:
            self._schema_mode = "legacy"
        return self._schema_mode

    async def ensure_schema(self) -> None:
        if asyncpg is None:
            return None
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS invite_requests (
                    id BIGSERIAL PRIMARY KEY,
                    email TEXT NOT NULL,
                    full_name TEXT DEFAULT '',
                    institution TEXT DEFAULT '',
                    purpose TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    reviewed_at TIMESTAMPTZ,
                    reviewed_by TEXT
                );
                """
            )
            await conn.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS invite_requests_email_pending
                ON invite_requests (email)
                WHERE status = 'pending';
                """
            )

    def _row_to_item(self, row: Any, mode: str) -> InviteRequest:
        if mode == "new":
            return InviteRequest(
                id=str(row["id"]),
                email=row["email"],
                name=row["full_name"],
                organization=row["institution"],
                note=row["purpose"],
                status=row["status"],
                created_at=row["created_at"].isoformat() if row["created_at"] else "",
                reviewed_at=row["reviewed_at"].isoformat() if row["reviewed_at"] else None,
                reviewed_by=row["reviewed_by"],
                invite_sent_at=None,
            )
        return InviteRequest(
            id=str(row["id"]),
            email=row["email"],
            name=row["name"],
            organization=row["organization"],
            note=row["note"],
            status=row["status"],
            created_at=row["created_at"].isoformat() if row["created_at"] else "",
            reviewed_at=row["reviewed_at"].isoformat() if row["reviewed_at"] else None,
            reviewed_by=row["reviewed_by"],
            invite_sent_at=row["invite_sent_at"].isoformat() if row["invite_sent_at"] else None,
        )

    async def create_request(self, payload: Dict[str, Any]) -> InviteRequest:
        email = payload.get("email", "").strip().lower()
        async with self._pool.acquire() as conn:
            mode = await self._resolve_schema_mode(conn)
            if mode == "new":
                existing = await conn.fetchrow(
                    """
                    SELECT id, email, full_name, institution, purpose, status, created_at, reviewed_at, reviewed_by
                    FROM invite_requests
                    WHERE email=$1 AND status='pending'
                    LIMIT 1
                    """,
                    email,
                )
                if existing:
                    return self._row_to_item(existing, mode)
                full_name = payload.get("full_name") or payload.get("name") or ""
                institution = payload.get("institution") or payload.get("organization") or ""
                purpose = payload.get("purpose") or payload.get("note") or ""
                row = await conn.fetchrow(
                    """
                    INSERT INTO invite_requests (email, full_name, institution, purpose)
                    VALUES ($1, $2, $3, $4)
                    RETURNING id, email, full_name, institution, purpose, status, created_at, reviewed_at, reviewed_by
                    """,
                    email,
                    full_name,
                    institution,
                    purpose,
                )
                return self._row_to_item(row, mode)
            existing = await conn.fetchrow(
                "SELECT * FROM invite_requests WHERE email=$1 AND status='pending' LIMIT 1",
                email,
            )
            if existing:
                return self._row_to_item(existing, mode)
            request_id = uuid4().hex
            row = await conn.fetchrow(
                """
                INSERT INTO invite_requests (id, email, name, organization, note)
                VALUES ($1, $2, $3, $4, $5)
                RETURNING *
                """,
                request_id,
                email,
                payload.get("name", "") or "",
                payload.get("organization", "") or "",
                payload.get("note", "") or "",
            )
            return self._row_to_item(row, mode)

    async def list_pending(self) -> List[InviteRequest]:
        async with self._pool.acquire() as conn:
            mode = await self._resolve_schema_mode(conn)
            if mode == "new":
                rows = await conn.fetch(
                    """
                    SELECT id, email, full_name, institution, purpose, status, created_at, reviewed_at, reviewed_by
                    FROM invite_requests
                    WHERE status='pending'
                    ORDER BY created_at DESC
                    """
                )
            else:
                rows = await conn.fetch(
                    "SELECT * FROM invite_requests WHERE status='pending' ORDER BY created_at DESC"
                )
            return [self._row_to_item(row, mode) for row in rows]

    async def get_request(self, request_id: str) -> Optional[InviteRequest]:
        async with self._pool.acquire() as conn:
            mode = await self._resolve_schema_mode(conn)
            target_id: Any = request_id
            if mode == "new":
                try:
                    target_id = int(request_id)
                except Exception:
                    return None
                row = await conn.fetchrow(
                    """
                    SELECT id, email, full_name, institution, purpose, status, created_at, reviewed_at, reviewed_by
                    FROM invite_requests
                    WHERE id=$1
                    """,
                    target_id,
                )
            else:
                row = await conn.fetchrow("SELECT * FROM invite_requests WHERE id=$1", target_id)
            if not row:
                return None
            return self._row_to_item(row, mode)

    async def mark_status(self, request_id: str, status: str, reviewer: Optional[str]) -> Optional[InviteRequest]:
        async with self._pool.acquire() as conn:
            mode = await self._resolve_schema_mode(conn)
            target_id: Any = request_id
            if mode == "new":
                try:
                    target_id = int(request_id)
                except Exception:
                    return None
                row = await conn.fetchrow(
                    """
                    UPDATE invite_requests
                    SET status=$2, reviewed_at=NOW(), reviewed_by=$3
                    WHERE id=$1
                    RETURNING id, email, full_name, institution, purpose, status, created_at, reviewed_at, reviewed_by
                    """,
                    target_id,
                    status,
                    reviewer,
                )
            else:
                row = await conn.fetchrow(
                    """
                    UPDATE invite_requests
                    SET status=$2, reviewed_at=NOW(), reviewed_by=$3
                    WHERE id=$1
                    RETURNING *
                    """,
                    target_id,
                    status,
                    reviewer,
                )
            if not row:
                return None
            return self._row_to_item(row, mode)

    async def mark_invited(self, request_id: str, reviewer: Optional[str]) -> Optional[InviteRequest]:
        async with self._pool.acquire() as conn:
            mode = await self._resolve_schema_mode(conn)
            target_id: Any = request_id
            if mode == "new":
                try:
                    target_id = int(request_id)
                except Exception:
                    return None
                row = await conn.fetchrow(
                    """
                    UPDATE invite_requests
                    SET status='approved', reviewed_at=NOW(), reviewed_by=$2
                    WHERE id=$1
                    RETURNING id, email, full_name, institution, purpose, status, created_at, reviewed_at, reviewed_by
                    """,
                    target_id,
                    reviewer,
                )
            else:
                row = await conn.fetchrow(
                    """
                    UPDATE invite_requests
                    SET status='approved', reviewed_at=NOW(), reviewed_by=$2, invite_sent_at=NOW()
                    WHERE id=$1
                    RETURNING *
                    """,
                    target_id,
                    reviewer,
                )
            if not row:
                return None
            return self._row_to_item(row, mode)
