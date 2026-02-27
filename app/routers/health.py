"""
UltraEvolve 健康检查与监控端点
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import Any, Dict, List

from fastapi import APIRouter, Request

try:
    import psutil  # type: ignore
except Exception:  # pragma: no cover
    psutil = None  # type: ignore

router = APIRouter(prefix="/health", tags=["health"])
_start_time = time.time()


def _system_metrics() -> Dict[str, Any]:
    if psutil is None:
        return {
            "cpu_percent": None,
            "memory_percent": None,
            "memory_available_mb": None,
            "disk_percent": None,
            "disk_free_gb": None,
            "metrics_available": False,
        }
    cpu_percent = psutil.cpu_percent(interval=0.1)
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    return {
        "cpu_percent": cpu_percent,
        "memory_percent": memory.percent,
        "memory_available_mb": memory.available / 1024 / 1024,
        "disk_percent": disk.percent,
        "disk_free_gb": disk.free / 1024 / 1024 / 1024,
        "metrics_available": True,
    }


async def _check_database_health(pg_pool) -> Dict[str, Any]:
    if not pg_pool:
        return {
            "status": "not_configured",
            "slow_queries_count": 0,
            "lock_waits": 0,
            "slow_queries": [],
        }
    try:
        async with pg_pool.acquire() as conn:
            await conn.execute("SELECT 1")
            slow_queries: List[Dict[str, Any]] = []
            lock_waits = 0
            try:
                rows = await conn.fetch(
                    """
                    SELECT pid, usename, query, now() - query_start AS duration
                    FROM pg_stat_activity
                    WHERE state = 'active'
                      AND now() - query_start > interval '5 seconds'
                      AND query NOT LIKE '%pg_stat_activity%'
                    LIMIT 5
                    """
                )
                slow_queries = [
                    {
                        "pid": row["pid"],
                        "user": row["usename"],
                        "duration_seconds": row["duration"].total_seconds(),
                        "query_preview": (row["query"] or "")[:100],
                    }
                    for row in rows
                ]
            except Exception:
                slow_queries = []
            try:
                lock_waits = await conn.fetchval(
                    "SELECT COUNT(*) FROM pg_locks WHERE NOT granted"
                )
            except Exception:
                lock_waits = 0
        return {
            "status": "healthy",
            "slow_queries_count": len(slow_queries),
            "lock_waits": lock_waits,
            "slow_queries": slow_queries,
        }
    except Exception as exc:
        return {
            "status": "unhealthy",
            "error": str(exc),
            "slow_queries_count": 0,
            "lock_waits": 0,
            "slow_queries": [],
        }


@router.get("/")
async def health_check():
    """Basic health check"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "uptime_seconds": int(time.time() - _start_time),
    }


@router.get("/detailed")
async def detailed_health(request: Request):
    """Detailed system status"""
    app_state = request.app.state
    pg_pool = getattr(app_state, "pg_pool", None)
    db_info = await _check_database_health(pg_pool)
    llm_client = getattr(app_state, "llm", None)
    llm_status = "healthy" if llm_client and llm_client.get("completion") else "unhealthy"

    system_metrics = _system_metrics()
    overall = (
        "healthy"
        if db_info["status"] in ("healthy", "not_configured") and llm_status == "healthy"
        else "degraded"
    )

    return {
        "status": overall,
        "timestamp": datetime.utcnow().isoformat(),
        "uptime_seconds": int(time.time() - _start_time),
        "system": system_metrics,
        "services": {
            "database": db_info,
            "llm": {"status": llm_status},
        },
    }


@router.get("/metrics")
async def prometheus_metrics():
    """Prometheus-style metrics"""
    metrics = _system_metrics()
    cpu = metrics.get("cpu_percent")
    memory = metrics.get("memory_percent")
    uptime = int(time.time() - _start_time)
    lines = [
        "# HELP ultraevolve_cpu_percent CPU usage percentage",
        "# TYPE ultraevolve_cpu_percent gauge",
        f"ultraevolve_cpu_percent {cpu if cpu is not None else 0}",
        "",
        "# HELP ultraevolve_memory_percent Memory usage percentage",
        "# TYPE ultraevolve_memory_percent gauge",
        f"ultraevolve_memory_percent {memory if memory is not None else 0}",
        "",
        "# HELP ultraevolve_uptime_seconds Application uptime in seconds",
        "# TYPE ultraevolve_uptime_seconds counter",
        f"ultraevolve_uptime_seconds {uptime}",
    ]
    return "\n".join(lines)
