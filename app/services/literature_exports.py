from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional


def _clean_text(text: str) -> str:
    return (text or "").replace("\r", " ").strip()


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", text or "").strip("_").lower()
    return cleaned or "ref"


def _format_source_line(idx: int, src: Dict[str, Any]) -> str:
    title = _clean_text(src.get("title") or src.get("url") or "")
    url = _clean_text(src.get("url") or "")
    venue = _clean_text(src.get("venue") or "")
    year = _clean_text(str(src.get("year") or ""))
    doi = _clean_text(src.get("doi") or "")
    parts = [p for p in [venue, year, f"doi:{doi}" if doi else ""] if p]
    meta = f" ({', '.join(parts)})" if parts else ""
    return f"[{idx}] {title}{meta} {url}".strip()


def build_markdown_report(
    query: str,
    summary: str,
    sources: List[Dict[str, Any]],
    all_sources: Optional[List[Dict[str, Any]]] = None,
) -> str:
    lines = ["# Literature Discovery Report", f"Query: {query}", ""]
    lines.append("## Synthesis Summary")
    lines.append(summary or "No summary available.")
    lines.append("")
    lines.append("## Cited Sources (match reference numbers in summary)")
    for idx, src in enumerate(sources, 1):
        lines.append(_format_source_line(idx, src))
    if all_sources:
        lines.append("")
        lines.append("## All Sources")
        for idx, src in enumerate(all_sources, 1):
            lines.append(_format_source_line(idx, src))
    return "\n".join(lines).strip() + "\n"


def build_html_report(
    query: str,
    summary: str,
    sources: List[Dict[str, Any]],
    all_sources: Optional[List[Dict[str, Any]]] = None,
) -> str:
    def source_list(items: Iterable[Dict[str, Any]]) -> str:
        rows = []
        for idx, src in enumerate(items, 1):
            rows.append(f"<li>{_format_source_line(idx, src)}</li>")
        return "\n".join(rows)

    all_block = ""
    if all_sources:
        all_block = f"<h2>All Sources</h2><ul>{source_list(all_sources)}</ul>"

    return f"""<!DOCTYPE html>
<html lang='zh'>
<head>
  <meta charset='UTF-8'>
  <style>
    body {{ font-family: Arial, sans-serif; color: #111; line-height: 1.6; }}
    h1, h2 {{ color: #0f172a; }}
    ul {{ padding-left: 18px; }}
  </style>
</head>
<body>
  <h1>Literature Discovery Report</h1>
  <p><strong>Query:</strong> {query}</p>
  <h2>Synthesis Summary</h2>
  <p>{summary}</p>
  <h2>Cited Sources (match reference numbers in summary)</h2>
  <ul>
    {source_list(sources)}
  </ul>
  {all_block}
</body>
</html>""".strip()


def build_jsonl_export(
    query: str,
    summary: str,
    sources: List[Dict[str, Any]],
    all_sources: Optional[List[Dict[str, Any]]] = None,
) -> str:
    lines = []
    payload = {
        "type": "summary",
        "query": query,
        "content": summary,
        "created_at": datetime.utcnow().isoformat(),
    }
    lines.append(json.dumps(payload, ensure_ascii=False))
    items = all_sources or sources
    for idx, src in enumerate(items, 1):
        lines.append(
            json.dumps(
                {
                    "type": "source",
                    "index": idx,
                    "title": src.get("title") or "",
                    "venue": src.get("venue") or "",
                    "year": src.get("year") or "",
                    "doi": src.get("doi") or "",
                    "url": src.get("url") or "",
                    "oa_pdf_url": src.get("oa_pdf_url") or "",
                    "oa_url": src.get("oa_url") or "",
                    "is_oa": src.get("is_oa") or False,
                    "source": src.get("source") or "",
                },
                ensure_ascii=False,
            )
        )
    return "\n".join(lines) + "\n"


def build_bibtex(items: List[Dict[str, Any]]) -> str:
    lines = []
    for idx, src in enumerate(items, 1):
        title = _clean_text(src.get("title") or "")
        year = _clean_text(str(src.get("year") or ""))
        venue = _clean_text(src.get("venue") or "")
        doi = _clean_text(src.get("doi") or "")
        url = _clean_text(src.get("url") or "")
        key = _slugify(f"{title}-{idx}")
        entry_type = "article" if venue else "misc"
        lines.append(f"@{entry_type}{{{key},")
        if title:
            lines.append(f"  title = {{{title}}},")
        if venue:
            lines.append(f"  journal = {{{venue}}},")
        if year:
            lines.append(f"  year = {{{year}}},")
        if doi:
            lines.append(f"  doi = {{{doi}}},")
        if url:
            lines.append(f"  url = {{{url}}},")
        lines.append("}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def build_ris(items: List[Dict[str, Any]]) -> str:
    lines = []
    for src in items:
        title = _clean_text(src.get("title") or "")
        year = _clean_text(str(src.get("year") or ""))
        venue = _clean_text(src.get("venue") or "")
        doi = _clean_text(src.get("doi") or "")
        url = _clean_text(src.get("url") or "")
        lines.append("TY  - JOUR")
        if title:
            lines.append(f"TI  - {title}")
        if venue:
            lines.append(f"JO  - {venue}")
        if year:
            lines.append(f"PY  - {year}")
        if doi:
            lines.append(f"DO  - {doi}")
        if url:
            lines.append(f"UR  - {url}")
        lines.append("ER  -")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


async def html_to_pdf_bytes(html: str) -> bytes:
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.set_content(html, wait_until="networkidle")
        pdf_bytes = await page.pdf(format="A4", print_background=True)
        await browser.close()
        return pdf_bytes
