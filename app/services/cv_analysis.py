from __future__ import annotations

import io
import json
import re
import zipfile
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET

from PyPDF2 import PdfReader


_MAX_CHARS = 120000
_STOPWORDS = {
    "the",
    "and",
    "with",
    "for",
    "from",
    "that",
    "this",
    "are",
    "was",
    "were",
    "your",
    "you",
    "its",
    "our",
    "their",
    "team",
    "work",
    "project",
    "research",
    "experience",
    "skills",
    "skill",
    "education",
    "university",
    "college",
    "department",
}


def extract_cv_text(filename: str, content_type: str, data: bytes) -> str:
    ext = (filename or "").lower().split(".")[-1]
    if ext == "pdf" or content_type == "application/pdf":
        text = _extract_pdf_text(data)
    elif ext == "docx" or content_type in {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }:
        text = _extract_docx_text(data)
    else:
        raise ValueError("Only PDF or DOCX resumes are supported")
    return _normalize_text(text)


def _extract_pdf_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    parts: List[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text:
            parts.append(text)
    return "\n".join(parts)


def _extract_docx_text(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        try:
            xml_text = archive.read("word/document.xml")
        except Exception:
            return ""
    try:
        root = ET.fromstring(xml_text)
    except Exception:
        return ""
    texts: List[str] = []
    for node in root.iter():
        if node.tag.endswith("}t") and node.text:
            texts.append(node.text)
    return " ".join(texts)


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if len(cleaned) > _MAX_CHARS:
        cleaned = cleaned[:_MAX_CHARS]
    return cleaned


def _simple_keywords(text: str, limit: int = 12) -> List[str]:
    if not text:
        return []
    terms = re.findall(r"[A-Za-z][A-Za-z0-9+/#\\-]{2,}", text)
    terms += re.findall(r"[\u4e00-\u9fff]{2,}", text)
    normed = [t.lower() for t in terms if t.lower() not in _STOPWORDS]
    counts = Counter(normed)
    return [t for t, _ in counts.most_common(limit)]


async def analyze_cv_with_llm(llm_client: Optional[Dict[str, Any]], text: str) -> Dict[str, Any]:
    if not llm_client or not text:
        keywords = _simple_keywords(text)
        return {"keywords": keywords, "titles": [], "summary": "Keywords generated (simple extraction). [1]"}
    prompt = (
        "你是职业发展与职位检索助手。基于以下简历内容，提取 10-15 个用于职位搜索的关键词短语，"
        "并给出 3-6 个目标职位名称（中英文均可）。输出严格 JSON："
        "{\"keywords\":[],\"titles\":[],\"summary\":\"...\"}。summary 需包含引用 [1]。"
    )
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": text[:8000]},
    ]
    completion = await llm_client["completion"](messages=messages, temperature=0.2)
    raw = completion["choices"][0]["message"]["content"] if completion else ""
    data = _safe_json(raw)
    if not data:
        keywords = _simple_keywords(text)
        return {"keywords": keywords, "titles": [], "summary": "Keywords generated (simple extraction). [1]"}
    keywords = [str(k).strip() for k in data.get("keywords", []) if str(k).strip()]
    titles = [str(t).strip() for t in data.get("titles", []) if str(t).strip()]
    summary = data.get("summary") or "Keywords generated. [1]"
    return {"keywords": keywords, "titles": titles, "summary": summary}


def _safe_json(raw: str) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None
