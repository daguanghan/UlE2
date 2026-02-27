from __future__ import annotations

import os
from typing import Any, Dict, Optional

import httpx


class UnpaywallService:
    def __init__(
        self,
        base_url: str = "https://api.unpaywall.org/v2",
        email: Optional[str] = None,
        timeout: int = 20,
    ) -> None:
        self.base_url = base_url
        self.email = email or os.environ.get("UNPAYWALL_EMAIL") or os.environ.get("CROSSREF_MAILTO")
        self.timeout = timeout

    async def lookup(self, doi: str) -> Optional[Dict[str, Any]]:
        if not self.email:
            return None
        doi_value = (doi or "").strip()
        if not doi_value:
            return None
        url = f"{self.base_url}/{doi_value}"
        params = {"email": self.email}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            payload = resp.json()
        best = payload.get("best_oa_location") or {}
        oa_pdf = best.get("url_for_pdf") or ""
        oa_url = best.get("url") or ""
        return {
            "is_oa": bool(payload.get("is_oa")),
            "oa_pdf_url": oa_pdf,
            "oa_url": oa_url,
            "license": best.get("license") or "",
        }
