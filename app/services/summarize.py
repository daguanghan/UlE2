from __future__ import annotations

import re
from typing import Any, Dict, List, Optional


class SummarizeService:
    def __init__(self, llm_client: Optional[Dict[str, Any]]):
        self.llm_client = llm_client

    async def summarize(
        self,
        query: str,
        sources: List[Dict[str, Any]],
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if not self.llm_client:
            raise RuntimeError("LLM 未配置")
        opts = options or {}
        lang = opts.get("language") or "zh"
        min_zh_chars = int(opts.get("min_zh_chars") or 0)
        min_en_words = int(opts.get("min_en_words") or 0)
        require_sections = bool(opts.get("require_sections", True))
        style_hint = opts.get("style") or "专业报告"

        lang_note = "中文" if lang == "zh" else "英文"
        length_note = ""
        if lang == "zh" and min_zh_chars:
            length_note = f"全文不少于 {min_zh_chars} 字中文。"
        if lang == "en" and min_en_words:
            length_note = f"全文不少于 {min_en_words} 个英文单词。"
        structure_note = "先给出一段总览摘要，再给出至少 5 个方向的小节，每个小节都要有引用。" if require_sections else "结构清晰，分点说明。"
        system_prompt = (
            f"你是一个检索与综述助手，写作风格为{style_hint}。"
            f"输出语言为{lang_note}。{length_note}"
            f"{structure_note}必须带编号引用 [1], [2]... 并与来源对应。"
        )

        def _format_source(idx: int, src: Dict[str, Any]) -> str:
            venue = src.get("venue") or ""
            year = src.get("year") or ""
            meta = " | ".join([p for p in [venue, str(year) if year else ""] if p])
            return f"[{idx+1}] {src.get('title') or src.get('url')}: {meta} {src.get('content','')[:400]}"

        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"问题: {query}\n\n来源：\n" + "\n".join(
                    _format_source(idx, src) for idx, src in enumerate(sources)
                ),
            },
        ]
        completion = await self.llm_client["completion"](messages=messages, temperature=0.3)
        answer = completion["choices"][0]["message"]["content"] if completion else ""
        if not answer:
            return {"answer": answer}

        def _count_zh_chars(text: str) -> int:
            return len(re.sub(r"\s+", "", text))

        def _count_en_words(text: str) -> int:
            return len(re.findall(r"[A-Za-z]+", text))

        need_expand = False
        if lang == "zh" and min_zh_chars and _count_zh_chars(answer) < min_zh_chars:
            need_expand = True
        if lang == "en" and min_en_words and _count_en_words(answer) < min_en_words:
            need_expand = True

        if need_expand:
            expand_prompt = (
                f"请在保留原有结构与引用编号的基础上扩展内容，{length_note}"
                "补充更多事实、方法、案例与趋势分析，避免空泛。"
            )
            expand_messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": expand_prompt + "\n\n原稿：\n" + answer},
            ]
            completion = await self.llm_client["completion"](messages=expand_messages, temperature=0.3)
            answer = completion["choices"][0]["message"]["content"] if completion else answer
        return {"answer": answer}
