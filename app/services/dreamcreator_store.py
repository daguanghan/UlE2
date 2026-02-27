from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import uuid4

try:
    import asyncpg
except Exception:  # pragma: no cover
    asyncpg = None  # type: ignore


class InMemoryDreamCreatorStore:
    def __init__(self) -> None:
        self._users: Dict[str, Dict[str, Any]] = {}
        self._ideas: Dict[str, Dict[str, Any]] = {}
        self._connections: List[Dict[str, Any]] = []
        self._comments: Dict[str, List[Dict[str, Any]]] = {}
        self._likes: set[tuple[str, str]] = set()
        self._lock = asyncio.Lock()

    async def ensure_schema(self) -> None:
        return None

    async def upsert_user(self, user_id: str, email: Optional[str], username: Optional[str]) -> Dict[str, Any]:
        async with self._lock:
            user = self._users.get(user_id)
            now = datetime.utcnow().isoformat()
            if not user:
                user = {
                    "id": user_id,
                    "username": username or f"user_{user_id[:8]}",
                    "email": email or "",
                    "avatar_url": "",
                    "bio": "",
                    "expertise": [],
                    "total_ideas": 0,
                    "approved_ideas": 0,
                    "contribution_score": 0.0,
                    "created_at": now,
                    "updated_at": now,
                }
            else:
                if username:
                    user["username"] = username
                if email:
                    user["email"] = email
                user["updated_at"] = now
            self._users[user_id] = user
            return dict(user)

    async def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            user = self._users.get(user_id)
            return dict(user) if user else None

    async def update_user_profile(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        async with self._lock:
            user = self._users.get(user_id)
            if not user:
                return None
            for key in ["username", "avatar_url", "bio", "expertise"]:
                if key in updates and updates[key] is not None:
                    user[key] = updates[key]
            user["updated_at"] = datetime.utcnow().isoformat()
            self._users[user_id] = user
            return dict(user)

    async def increment_user_counts(self, user_id: str, total_delta: int, approved_delta: int, score_delta: float) -> None:
        async with self._lock:
            user = self._users.get(user_id)
            if not user:
                return None
            user["total_ideas"] += total_delta
            user["approved_ideas"] += approved_delta
            user["contribution_score"] += score_delta
            user["updated_at"] = datetime.utcnow().isoformat()

    async def list_leaderboard(self, limit: int) -> List[Dict[str, Any]]:
        async with self._lock:
            users = list(self._users.values())
        users.sort(key=lambda u: (u.get("approved_ideas", 0), u.get("total_ideas", 0)), reverse=True)
        return [dict(u) for u in users[:limit]]

    async def create_idea(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        async with self._lock:
            idea = dict(payload)
            self._ideas[idea["id"]] = idea
            return dict(idea)

    async def get_idea(self, idea_id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            idea = self._ideas.get(idea_id)
            return dict(idea) if idea else None

    async def update_idea(self, idea_id: str, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        async with self._lock:
            idea = self._ideas.get(idea_id)
            if not idea or idea.get("user_id") != user_id:
                return None
            for key in ["title", "description", "category", "tags"]:
                if key in updates and updates[key] is not None:
                    idea[key] = updates[key]
            idea["updated_at"] = datetime.utcnow().isoformat()
            self._ideas[idea_id] = idea
            return dict(idea)

    async def archive_idea(self, idea_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            idea = self._ideas.get(idea_id)
            if not idea or idea.get("user_id") != user_id:
                return None
            idea["status"] = "archived"
            idea["updated_at"] = datetime.utcnow().isoformat()
            self._ideas[idea_id] = idea
            return dict(idea)

    async def list_ideas(
        self,
        status: Optional[str] = None,
        user_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        async with self._lock:
            ideas = list(self._ideas.values())
        if status:
            ideas = [idea for idea in ideas if idea.get("status") == status]
        if user_id:
            ideas = [idea for idea in ideas if idea.get("user_id") == user_id]
        ideas.sort(key=lambda i: i.get("created_at", ""), reverse=True)
        return [dict(i) for i in ideas[offset : offset + limit]]

    async def count_ideas(self, status: Optional[str] = None) -> int:
        async with self._lock:
            ideas = list(self._ideas.values())
        if status:
            ideas = [idea for idea in ideas if idea.get("status") == status]
        return len(ideas)

    async def add_connection(self, payload: Dict[str, Any]) -> None:
        async with self._lock:
            item = dict(payload)
            if "from" not in item and item.get("from_idea_id"):
                item["from"] = item["from_idea_id"]
            if "to" not in item and item.get("to_idea_id"):
                item["to"] = item["to_idea_id"]
            self._connections.append(item)

    async def list_connections(self) -> List[Dict[str, Any]]:
        async with self._lock:
            return [dict(c) for c in self._connections]

    async def add_comment(self, idea_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        async with self._lock:
            comments = self._comments.setdefault(idea_id, [])
            comments.append(dict(payload))
            idea = self._ideas.get(idea_id)
            if idea:
                idea["comment_count"] = idea.get("comment_count", 0) + 1
                idea["updated_at"] = datetime.utcnow().isoformat()
            return dict(payload)

    async def list_comments(self, idea_id: str) -> List[Dict[str, Any]]:
        async with self._lock:
            comments = self._comments.get(idea_id, [])
            return [dict(c) for c in comments]

    async def add_like(self, idea_id: str, user_id: str) -> bool:
        key = (idea_id, user_id)
        async with self._lock:
            if key in self._likes:
                return False
            self._likes.add(key)
            idea = self._ideas.get(idea_id)
            if idea:
                idea["like_count"] = idea.get("like_count", 0) + 1
                idea["updated_at"] = datetime.utcnow().isoformat()
            return True


class PostgresDreamCreatorStore:
    def __init__(self, pool: Any) -> None:
        self._pool = pool
        self._schema_ready = False
        self._lock = asyncio.Lock()

    async def ensure_schema(self) -> None:
        if self._schema_ready:
            return
        async with self._lock:
            if self._schema_ready:
                return
            async with self._pool.acquire() as conn:
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS dreamcreator_users (
                        id TEXT PRIMARY KEY,
                        username TEXT UNIQUE,
                        email TEXT,
                        avatar_url TEXT,
                        bio TEXT,
                        expertise TEXT[] DEFAULT ARRAY[]::TEXT[],
                        total_ideas INTEGER DEFAULT 0,
                        approved_ideas INTEGER DEFAULT 0,
                        contribution_score DOUBLE PRECISION DEFAULT 0.0,
                        created_at TIMESTAMPTZ DEFAULT NOW(),
                        updated_at TIMESTAMPTZ DEFAULT NOW()
                    );
                    """
                )
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS dreamcreator_ideas (
                        id TEXT PRIMARY KEY,
                        user_id TEXT REFERENCES dreamcreator_users(id) ON DELETE CASCADE,
                        title TEXT NOT NULL,
                        description TEXT NOT NULL,
                        category TEXT,
                        tags TEXT[] DEFAULT ARRAY[]::TEXT[],
                        ai_verdict TEXT,
                        ai_scores JSONB,
                        ai_total_score DOUBLE PRECISION,
                        ai_reasoning TEXT,
                        ai_suggestions TEXT,
                        node_type TEXT,
                        parent_node_id TEXT,
                        position_x DOUBLE PRECISION,
                        position_y DOUBLE PRECISION,
                        position_z DOUBLE PRECISION,
                        view_count INTEGER DEFAULT 0,
                        like_count INTEGER DEFAULT 0,
                        comment_count INTEGER DEFAULT 0,
                        status TEXT DEFAULT 'pending',
                        created_at TIMESTAMPTZ DEFAULT NOW(),
                        updated_at TIMESTAMPTZ DEFAULT NOW()
                    );
                    """
                )
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS dreamcreator_connections (
                        id TEXT PRIMARY KEY,
                        from_idea_id TEXT REFERENCES dreamcreator_ideas(id) ON DELETE CASCADE,
                        to_idea_id TEXT REFERENCES dreamcreator_ideas(id) ON DELETE CASCADE,
                        relationship_type TEXT,
                        strength DOUBLE PRECISION DEFAULT 0.5,
                        created_at TIMESTAMPTZ DEFAULT NOW()
                    );
                    """
                )
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS dreamcreator_comments (
                        id TEXT PRIMARY KEY,
                        idea_id TEXT REFERENCES dreamcreator_ideas(id) ON DELETE CASCADE,
                        user_id TEXT REFERENCES dreamcreator_users(id) ON DELETE CASCADE,
                        content TEXT NOT NULL,
                        parent_comment_id TEXT,
                        created_at TIMESTAMPTZ DEFAULT NOW()
                    );
                    """
                )
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS dreamcreator_likes (
                        id TEXT PRIMARY KEY,
                        idea_id TEXT REFERENCES dreamcreator_ideas(id) ON DELETE CASCADE,
                        user_id TEXT REFERENCES dreamcreator_users(id) ON DELETE CASCADE,
                        created_at TIMESTAMPTZ DEFAULT NOW()
                    );
                    """
                )
                await conn.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS dreamcreator_likes_unique ON dreamcreator_likes(idea_id, user_id);"
                )
                await conn.execute(
                    "CREATE INDEX IF NOT EXISTS dreamcreator_ideas_status_idx ON dreamcreator_ideas(status);"
                )
                await conn.execute(
                    "CREATE INDEX IF NOT EXISTS dreamcreator_ideas_user_idx ON dreamcreator_ideas(user_id);"
                )
                await conn.execute(
                    "CREATE INDEX IF NOT EXISTS dreamcreator_ideas_created_idx ON dreamcreator_ideas(created_at);"
                )
                await conn.execute(
                    "CREATE INDEX IF NOT EXISTS dreamcreator_connections_from_idx ON dreamcreator_connections(from_idea_id);"
                )
                await conn.execute(
                    "CREATE INDEX IF NOT EXISTS dreamcreator_comments_idea_idx ON dreamcreator_comments(idea_id);"
                )
            self._schema_ready = True

    async def upsert_user(self, user_id: str, email: Optional[str], username: Optional[str]) -> Dict[str, Any]:
        await self.ensure_schema()
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO dreamcreator_users (id, username, email, created_at, updated_at)
                VALUES ($1, $2, $3, NOW(), NOW())
                ON CONFLICT (id) DO UPDATE SET
                    username = COALESCE(EXCLUDED.username, dreamcreator_users.username),
                    email = COALESCE(EXCLUDED.email, dreamcreator_users.email),
                    updated_at = NOW();
                """,
                user_id,
                username,
                email,
            )
            row = await conn.fetchrow(
                """
                SELECT id, username, email, avatar_url, bio, expertise, total_ideas, approved_ideas,
                       contribution_score, created_at, updated_at
                FROM dreamcreator_users
                WHERE id = $1;
                """,
                user_id,
            )
        return _row_to_user(row)

    async def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        await self.ensure_schema()
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT id, username, email, avatar_url, bio, expertise, total_ideas, approved_ideas,
                       contribution_score, created_at, updated_at
                FROM dreamcreator_users
                WHERE id = $1;
                """,
                user_id,
            )
        return _row_to_user(row) if row else None

    async def update_user_profile(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        await self.ensure_schema()
        username = updates.get("username")
        avatar_url = updates.get("avatar_url")
        bio = updates.get("bio")
        expertise = updates.get("expertise")
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE dreamcreator_users
                SET username = COALESCE($2, username),
                    avatar_url = COALESCE($3, avatar_url),
                    bio = COALESCE($4, bio),
                    expertise = COALESCE($5, expertise),
                    updated_at = NOW()
                WHERE id = $1
                RETURNING id, username, email, avatar_url, bio, expertise, total_ideas, approved_ideas,
                          contribution_score, created_at, updated_at;
                """,
                user_id,
                username,
                avatar_url,
                bio,
                expertise,
            )
        return _row_to_user(row) if row else None

    async def increment_user_counts(self, user_id: str, total_delta: int, approved_delta: int, score_delta: float) -> None:
        await self.ensure_schema()
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE dreamcreator_users
                SET total_ideas = total_ideas + $2,
                    approved_ideas = approved_ideas + $3,
                    contribution_score = contribution_score + $4,
                    updated_at = NOW()
                WHERE id = $1;
                """,
                user_id,
                total_delta,
                approved_delta,
                score_delta,
            )

    async def list_leaderboard(self, limit: int) -> List[Dict[str, Any]]:
        await self.ensure_schema()
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, username, email, avatar_url, bio, expertise, total_ideas, approved_ideas,
                       contribution_score, created_at, updated_at
                FROM dreamcreator_users
                ORDER BY approved_ideas DESC, total_ideas DESC
                LIMIT $1;
                """,
                limit,
            )
        return [_row_to_user(row) for row in rows]

    async def create_idea(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        await self.ensure_schema()
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO dreamcreator_ideas (
                    id, user_id, title, description, category, tags,
                    ai_verdict, ai_scores, ai_total_score, ai_reasoning, ai_suggestions,
                    node_type, parent_node_id, position_x, position_y, position_z,
                    view_count, like_count, comment_count, status, created_at, updated_at
                )
                VALUES (
                    $1,$2,$3,$4,$5,$6,
                    $7,$8,$9,$10,$11,
                    $12,$13,$14,$15,$16,
                    $17,$18,$19,$20,NOW(),NOW()
                )
                RETURNING *;
                """,
                payload.get("id"),
                payload.get("user_id"),
                payload.get("title"),
                payload.get("description"),
                payload.get("category"),
                payload.get("tags"),
                payload.get("ai_verdict"),
                payload.get("ai_scores"),
                payload.get("ai_total_score"),
                payload.get("ai_reasoning"),
                payload.get("ai_suggestions"),
                payload.get("node_type"),
                payload.get("parent_node_id"),
                payload.get("position_x"),
                payload.get("position_y"),
                payload.get("position_z"),
                payload.get("view_count", 0),
                payload.get("like_count", 0),
                payload.get("comment_count", 0),
                payload.get("status"),
            )
        return _row_to_idea(row)

    async def get_idea(self, idea_id: str) -> Optional[Dict[str, Any]]:
        await self.ensure_schema()
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM dreamcreator_ideas WHERE id = $1;", idea_id)
        return _row_to_idea(row) if row else None

    async def update_idea(self, idea_id: str, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        await self.ensure_schema()
        title = updates.get("title")
        description = updates.get("description")
        category = updates.get("category")
        tags = updates.get("tags")
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE dreamcreator_ideas
                SET title = COALESCE($3, title),
                    description = COALESCE($4, description),
                    category = COALESCE($5, category),
                    tags = COALESCE($6, tags),
                    updated_at = NOW()
                WHERE id = $1 AND user_id = $2
                RETURNING *;
                """,
                idea_id,
                user_id,
                title,
                description,
                category,
                tags,
            )
        return _row_to_idea(row) if row else None

    async def archive_idea(self, idea_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        await self.ensure_schema()
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE dreamcreator_ideas
                SET status = 'archived', updated_at = NOW()
                WHERE id = $1 AND user_id = $2
                RETURNING *;
                """,
                idea_id,
                user_id,
            )
        return _row_to_idea(row) if row else None

    async def list_ideas(
        self,
        status: Optional[str] = None,
        user_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        await self.ensure_schema()
        clauses = []
        values: List[Any] = []
        if status:
            clauses.append(f"status = ${len(values) + 1}")
            values.append(status)
        if user_id:
            clauses.append(f"user_id = ${len(values) + 1}")
            values.append(user_id)
        where_sql = " WHERE " + " AND ".join(clauses) if clauses else ""
        values.append(limit)
        limit_idx = len(values)
        values.append(offset)
        offset_idx = len(values)
        sql = (
            "SELECT * FROM dreamcreator_ideas"
            + where_sql
            + f" ORDER BY created_at DESC LIMIT ${limit_idx} OFFSET ${offset_idx};"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql, *values)
        return [_row_to_idea(row) for row in rows]

    async def count_ideas(self, status: Optional[str] = None) -> int:
        await self.ensure_schema()
        sql = "SELECT COUNT(*) FROM dreamcreator_ideas"
        values: List[Any] = []
        if status:
            sql += " WHERE status = $1"
            values.append(status)
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(sql, *values)
        return int(row["count"]) if row else 0

    async def add_connection(self, payload: Dict[str, Any]) -> None:
        await self.ensure_schema()
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO dreamcreator_connections (id, from_idea_id, to_idea_id, relationship_type, strength, created_at)
                VALUES ($1,$2,$3,$4,$5,NOW());
                """,
                payload.get("id"),
                payload.get("from_idea_id"),
                payload.get("to_idea_id"),
                payload.get("relationship_type"),
                payload.get("strength"),
            )

    async def list_connections(self) -> List[Dict[str, Any]]:
        await self.ensure_schema()
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT id, from_idea_id, to_idea_id, relationship_type, strength, created_at FROM dreamcreator_connections;"
            )
        return [_row_to_connection(row) for row in rows]

    async def add_comment(self, idea_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        await self.ensure_schema()
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO dreamcreator_comments (id, idea_id, user_id, content, parent_comment_id, created_at)
                VALUES ($1,$2,$3,$4,$5,NOW())
                RETURNING id, idea_id, user_id, content, parent_comment_id, created_at;
                """,
                payload.get("id"),
                idea_id,
                payload.get("user_id"),
                payload.get("content"),
                payload.get("parent_comment_id"),
            )
            await conn.execute(
                "UPDATE dreamcreator_ideas SET comment_count = comment_count + 1, updated_at = NOW() WHERE id = $1;",
                idea_id,
            )
        return _row_to_comment(row)

    async def list_comments(self, idea_id: str) -> List[Dict[str, Any]]:
        await self.ensure_schema()
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, idea_id, user_id, content, parent_comment_id, created_at
                FROM dreamcreator_comments
                WHERE idea_id = $1
                ORDER BY created_at ASC;
                """,
                idea_id,
            )
        return [_row_to_comment(row) for row in rows]

    async def add_like(self, idea_id: str, user_id: str) -> bool:
        await self.ensure_schema()
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO dreamcreator_likes (id, idea_id, user_id, created_at)
                VALUES ($1,$2,$3,NOW())
                ON CONFLICT (idea_id, user_id) DO NOTHING
                RETURNING id;
                """,
                uuid4().hex,
                idea_id,
                user_id,
            )
            if row:
                await conn.execute(
                    "UPDATE dreamcreator_ideas SET like_count = like_count + 1, updated_at = NOW() WHERE id = $1;",
                    idea_id,
                )
        return bool(row)


def _row_to_user(row: Any) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "username": row["username"],
        "email": row["email"],
        "avatar_url": row["avatar_url"],
        "bio": row["bio"],
        "expertise": list(row["expertise"] or []),
        "total_ideas": row["total_ideas"],
        "approved_ideas": row["approved_ideas"],
        "contribution_score": float(row["contribution_score"] or 0.0),
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


def _row_to_idea(row: Any) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "title": row["title"],
        "description": row["description"],
        "category": row["category"],
        "tags": list(row["tags"] or []),
        "ai_verdict": row["ai_verdict"],
        "ai_scores": row["ai_scores"],
        "ai_total_score": float(row["ai_total_score"] or 0.0),
        "ai_reasoning": row["ai_reasoning"],
        "ai_suggestions": row["ai_suggestions"],
        "node_type": row["node_type"],
        "parent_node_id": row["parent_node_id"],
        "position_x": row["position_x"],
        "position_y": row["position_y"],
        "position_z": row["position_z"],
        "view_count": row["view_count"],
        "like_count": row["like_count"],
        "comment_count": row["comment_count"],
        "status": row["status"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


def _row_to_connection(row: Any) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "from": row["from_idea_id"],
        "to": row["to_idea_id"],
        "type": row["relationship_type"],
        "strength": float(row["strength"] or 0.0),
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
    }


def _row_to_comment(row: Any) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "idea_id": row["idea_id"],
        "user_id": row["user_id"],
        "content": row["content"],
        "parent_comment_id": row["parent_comment_id"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
    }
