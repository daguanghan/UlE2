from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import uuid4

_CITATION_RE = re.compile(r"\[\d+\]")


def _citation_errors(result: Any, sources: List[Dict[str, Any]]) -> List[str]:
    if not sources:
        return []
    target = None
    if isinstance(result, str):
        target = result
    elif isinstance(result, dict) and isinstance(result.get("markdown"), str):
        target = result.get("markdown")
    if not target:
        return []
    if not _CITATION_RE.search(target):
        return ["答案缺少引用编号"]
    return []


def build_response(
    request_payload: Dict[str, Any],
    result: Any,
    sources: List[Dict[str, Any]],
    stats: Optional[Dict[str, Any]] = None,
    errors: Optional[List[str]] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    payload_errors: List[str] = []
    if errors:
        payload_errors.extend(errors)
    payload_errors.extend(_citation_errors(result, sources))

    return {
        "id": uuid4().hex,
        "created_at": datetime.utcnow().isoformat(),
        "request": request_payload,
        "result": result,
        "sources": sources,
        "stats": stats or {},
        "errors": payload_errors,
        "meta": meta or {},
    }
