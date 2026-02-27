"""
UltraEvolve 超体网 - 结构化日志配置
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
import time
from datetime import datetime
from functools import wraps
from typing import Any, Callable, Dict


class JSONFormatter(logging.Formatter):
    """JSON format logging"""

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        if hasattr(record, "user_id"):
            payload["user_id"] = record.user_id
        if hasattr(record, "session_id"):
            payload["session_id"] = record.session_id
        if hasattr(record, "duration_ms"):
            payload["duration_ms"] = record.duration_ms

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False)


def setup_logging(log_level: str = "INFO", json_format: bool = True) -> None:
    """Configure global logging"""
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    root_logger.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    if json_format:
        handler.setFormatter(JSONFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
            )
        )

    root_logger.addHandler(handler)

    logging.getLogger("uvicorn.access").handlers = [handler]
    logging.getLogger("uvicorn.error").handlers = [handler]


def log_performance(logger: logging.Logger) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Record function execution time"""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        if asyncio.iscoroutinefunction(func):

            @wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                start = time.time()
                try:
                    result = await func(*args, **kwargs)
                    duration_ms = (time.time() - start) * 1000
                    logger.info(
                        "%s executed successfully",
                        func.__name__,
                        extra={"duration_ms": duration_ms},
                    )
                    return result
                except Exception as exc:
                    duration_ms = (time.time() - start) * 1000
                    logger.error(
                        "%s execution failed: %s",
                        func.__name__,
                        exc,
                        extra={"duration_ms": duration_ms},
                    )
                    raise

            return async_wrapper

        @wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            start = time.time()
            try:
                result = func(*args, **kwargs)
                duration_ms = (time.time() - start) * 1000
                logger.info(
                    "%s executed successfully",
                    func.__name__,
                    extra={"duration_ms": duration_ms},
                )
                return result
            except Exception as exc:
                duration_ms = (time.time() - start) * 1000
                logger.error(
                    "%s execution failed: %s",
                    func.__name__,
                    exc,
                    extra={"duration_ms": duration_ms},
                )
                raise

        return sync_wrapper

    return decorator
