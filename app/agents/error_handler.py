"""
UltraEvolve 超体网 - 智能错误处理与自动恢复
"""
from __future__ import annotations

import logging
import traceback
from datetime import datetime
from typing import Any, Callable, Dict, Optional, Tuple

logger = logging.getLogger(__name__)


class ErrorRecovery:
    """Error auto-recovery strategy"""

    def __init__(self) -> None:
        self.error_count: Dict[str, int] = {}
        self.last_error: Dict[str, datetime] = {}

    async def execute_with_recovery(
        self,
        func: Callable[..., Any],
        *args: Any,
        max_retries: int = 3,
        fallback_result: Any = None,
        **kwargs: Any,
    ) -> Tuple[Any, Optional[str]]:
        """
        Execute function with auto-retry

        Returns:
            (result, error_message)
        """
        func_name = getattr(func, "__name__", "unknown")

        for attempt in range(max_retries):
            try:
                result = await func(*args, **kwargs)
                if func_name in self.error_count:
                    del self.error_count[func_name]
                return result, None
            except Exception as exc:
                error_msg = f"{func_name} failed (attempt {attempt + 1}/{max_retries}): {exc}"
                logger.warning(error_msg)
                self.error_count[func_name] = self.error_count.get(func_name, 0) + 1
                self.last_error[func_name] = datetime.utcnow()
                if attempt == max_retries - 1:
                    logger.error(
                        "%s completely failed:\n%s",
                        func_name,
                        traceback.format_exc(),
                    )
                    return fallback_result, error_msg

        return fallback_result, "Unknown error"

    def get_error_stats(self) -> Dict[str, Any]:
        """Get error statistics"""
        return {
            "total_errors": sum(self.error_count.values()),
            "error_by_function": dict(self.error_count),
            "last_errors": {
                func: ts.isoformat() for func, ts in self.last_error.items()
            },
        }


_error_recovery = ErrorRecovery()


def get_error_recovery() -> ErrorRecovery:
    """Get global error recovery instance"""
    return _error_recovery
