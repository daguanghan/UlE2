from __future__ import annotations

import asyncio
import os
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional


class EpoOpsService:
    def __init__(self, key: Optional[str] = None, secret: Optional[str] = None) -> None:
        self.key = key or os.environ.get("EPO_OPS_KEY")
        self.secret = secret or os.environ.get("EPO_OPS_SECRET")

    async def search(self, query: str, max_results: int = 6) -> List[Dict[str, Any]]:
        if not self.key or not self.secret:
            return []
        try:
            import epo_ops  # type: ignore
        except Exception:
            return []

        def _call():
            client = epo_ops.Client(key=self.key, secret=self.secret)
            cql = f'ti="{query}"'
            return client.published_data_search(cql, range_begin=1, range_end=max_results, constituents=["biblio"])

        try:
            response = await asyncio.to_thread(_call)
        except Exception:
            return []
        status_code = getattr(response, "status_code", 0)
        if status_code != 200:
            return []
        xml_bytes = getattr(response, "content", b"")
        if not xml_bytes:
            return []
        return _parse_ops_xml(xml_bytes, query)


def _first_text(node: ET.Element, path: str) -> str:
    found = node.find(path)
    if found is not None and found.text:
        return found.text.strip()
    return ""


def _parse_ops_xml(xml_bytes: bytes, query: str) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    try:
        root = ET.fromstring(xml_bytes)
    except Exception:
        return results
    for doc in root.findall(".//{*}exchange-document"):
        title = _first_text(doc, ".//{*}invention-title")
        number = _first_text(doc, ".//{*}publication-reference//{*}doc-number")
        date = _first_text(doc, ".//{*}publication-reference//{*}date")
        abstract = _first_text(doc, ".//{*}abstract//{*}p")
        url = ""
        if number:
            url = f"https://worldwide.espacenet.com/patent/search?q={number}"
        else:
            url = f"https://worldwide.espacenet.com/patent/search?q={query}"
        content_bits = []
        if date:
            content_bits.append(f"date: {date}")
        if abstract:
            content_bits.append(abstract)
        content = " | ".join(content_bits)
        results.append(
            {
                "url": url,
                "title": title or number or url,
                "content": content,
                "score": None,
            }
        )
    return results
