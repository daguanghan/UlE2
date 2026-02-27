from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from dateutil import parser as date_parser


def _parse_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = date_parser.parse(value)
    except Exception:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _within_days(dt: Optional[datetime], days: int) -> bool:
    if not dt:
        return False
    return dt >= datetime.utcnow() - timedelta(days=days)


def _normalize_text(text: str) -> str:
    return "".join(ch.lower() for ch in text if ch.isalnum())


def _dedup_key(item: Dict[str, Any]) -> str:
    link = (item.get("link") or "").strip()
    if link:
        return link
    parts = [item.get("title", ""), item.get("org", ""), item.get("date", "")]
    return _normalize_text(" ".join(parts))


class InMemoryJobStore:
    def __init__(self):
        self._items: Dict[str, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()
        self.last_refresh_at: Optional[datetime] = None

    async def upsert_jobs(self, items: List[Dict[str, Any]]) -> int:
        inserted = 0
        async with self._lock:
            for item in items:
                key = _dedup_key(item)
                if key in self._items:
                    self._items[key].update(item)
                    continue
                self._items[key] = item
                inserted += 1
        return inserted

    async def query_jobs(
        self, keywords: str, region: str, posted_within_days: int, apply_keyword_filter: bool = True
    ) -> List[Dict[str, Any]]:
        keywords_lower = keywords.lower().strip()
        region_lower = region.lower().strip()
        async with self._lock:
            items = list(self._items.values())

        filtered: List[Dict[str, Any]] = []
        for item in items:
            if region_lower and (item.get("region") or "").lower() != region_lower:
                continue
            published_at = _parse_datetime(item.get("date"))
            if posted_within_days and published_at:
                if not _within_days(published_at, posted_within_days):
                    continue
            if keywords_lower and apply_keyword_filter:
                hay = " ".join([item.get("title", ""), item.get("org", ""), item.get("summary", "")]).lower()
                if keywords_lower not in hay:
                    continue
            filtered.append(item)

        filtered.sort(key=lambda x: _parse_datetime(x.get("date")) or datetime.min, reverse=True)
        return filtered


class PostgresJobStore:
    def __init__(self, pool):
        self.pool = pool
        self._lock = asyncio.Lock()
        self._schema_ready = False
        self.last_refresh_at: Optional[datetime] = None

    async def _ensure_schema(self):
        if self._schema_ready:
            return
        async with self._lock:
            if self._schema_ready:
                return
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS jobs (
                        link TEXT PRIMARY KEY,
                        title TEXT,
                        org TEXT,
                        location TEXT,
                        date TEXT,
                        published_at TIMESTAMP,
                        source TEXT,
                        region TEXT,
                        summary TEXT,
                        updated_at TIMESTAMP
                    )
                    """
                )
                await conn.execute(
                    "CREATE INDEX IF NOT EXISTS jobs_published_at_idx ON jobs(published_at)"
                )
            self._schema_ready = True

    async def upsert_jobs(self, items: List[Dict[str, Any]]) -> int:
        await self._ensure_schema()
        now = datetime.utcnow()
        records: List[Tuple[Any, ...]] = []
        for item in items:
            published_at = _parse_datetime(item.get("date"))
            records.append(
                (
                    item.get("link"),
                    item.get("title"),
                    item.get("org"),
                    item.get("location"),
                    item.get("date"),
                    published_at,
                    item.get("source"),
                    item.get("region"),
                    item.get("summary"),
                    now,
                )
            )
        if not records:
            return 0
        async with self.pool.acquire() as conn:
            await conn.executemany(
                """
                INSERT INTO jobs (link, title, org, location, date, published_at, source, region, summary, updated_at)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
                ON CONFLICT (link) DO UPDATE SET
                    title = EXCLUDED.title,
                    org = EXCLUDED.org,
                    location = EXCLUDED.location,
                    date = EXCLUDED.date,
                    published_at = EXCLUDED.published_at,
                    source = EXCLUDED.source,
                    region = EXCLUDED.region,
                    summary = EXCLUDED.summary,
                    updated_at = EXCLUDED.updated_at
                """,
                records,
            )
        return len(records)

    async def query_jobs(
        self, keywords: str, region: str, posted_within_days: int, apply_keyword_filter: bool = True
    ) -> List[Dict[str, Any]]:
        await self._ensure_schema()
        clauses = []
        values: List[Any] = []
        if region:
            clauses.append(f"region = ${len(values) + 1}")
            values.append(region)
        if keywords and apply_keyword_filter:
            clauses.append(
                f"(title ILIKE ${len(values) + 1} OR org ILIKE ${len(values) + 1} OR summary ILIKE ${len(values) + 1})"
            )
            values.append(f"%{keywords}%")
        if posted_within_days:
            clauses.append(f"(published_at >= ${len(values) + 1} OR published_at IS NULL)")
            values.append(datetime.utcnow() - timedelta(days=posted_within_days))
        where_sql = " WHERE " + " AND ".join(clauses) if clauses else ""

        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                f"""
                SELECT link, title, org, location, date, source, region, summary, updated_at
                FROM jobs
                {where_sql}
                ORDER BY published_at DESC NULLS LAST
                LIMIT 200
                """,
                *values,
            )

        return [
            {
                "link": r["link"],
                "title": r["title"],
                "org": r["org"],
                "location": r["location"],
                "date": r["date"],
                "source": r["source"],
                "region": r["region"],
                "summary": r["summary"],
                "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            }
            for r in rows
        ]
