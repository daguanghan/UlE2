"""
P-KG 专业知识库智能体 - 基于 RAG 的文档问答
"""
from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path
from typing import Any, Optional

from app.agents.tools.base_tool import BaseTool


class PKGTool(BaseTool):
    """P-KG 专业知识库 - UltraEvolve 技术文档问答"""

    name = "pkg"
    description = "UltraEvolve 内部技术知识库：查询多智能体架构与开发方案"

    def __init__(self) -> None:
        self.vectorstore = None
        self.qa_chain = None
        self._initialized = False

    def _lazy_init(self) -> None:
        if self._initialized:
            return
        try:
            from langchain_community.vectorstores import FAISS
            from langchain_openai import ChatOpenAI, OpenAIEmbeddings
            from langchain.chains import RetrievalQA
        except Exception as exc:  # pragma: no cover
            raise RuntimeError(f"缺少依赖，请先安装 langchain/faiss: {exc}")

        base_dir = Path(__file__).resolve().parents[3]
        vectorstore_path = base_dir / "vectorstore" / "pkg_knowledge_base"
        if not vectorstore_path.exists():
            raise FileNotFoundError(
                "向量库不存在，请先运行: python3 scripts/build_pkg_vectorstore.py"
            )

        api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("LITELLM_API_KEY")
        if not api_key:
            raise ValueError("未配置 OPENAI_API_KEY 或 LITELLM_API_KEY")

        embeddings = OpenAIEmbeddings(api_key=api_key, model="text-embedding-3-small")
        self.vectorstore = FAISS.load_local(
            str(vectorstore_path),
            embeddings,
            allow_dangerous_deserialization=True,
        )

        llm = ChatOpenAI(model="gpt-4o-mini", api_key=api_key, temperature=0.2)
        self.qa_chain = RetrievalQA.from_chain_type(
            llm=llm,
            chain_type="stuff",
            retriever=self.vectorstore.as_retriever(
                search_type="similarity", search_kwargs={"k": 3}
            ),
            return_source_documents=True,
        )
        self._initialized = True

    async def execute(self, query: str, app_state: Optional[Any] = None, **kwargs) -> str:
        try:
            cache_key = hashlib.md5(query.encode("utf-8")).hexdigest()
            if not hasattr(self, "_query_cache"):
                self._query_cache = {}
            cached = self._query_cache.get(cache_key)
            if cached and time.time() - cached[0] < 3600:
                return cached[1]

            self._lazy_init()
            result = await self.qa_chain.ainvoke({"query": query})
            answer = result.get("result", "")
            sources = result.get("source_documents", [])
            lines = [f"💡 回答:\n{answer}\n", "📚 参考来源:"]
            for idx, doc in enumerate(sources, 1):
                source_file = Path(doc.metadata.get("source", "unknown")).name
                snippet = doc.page_content[:150].replace("\n", " ")
                lines.append(f"{idx}. {source_file}: {snippet}...")
            formatted = "\n".join(lines)
            self._query_cache[cache_key] = (time.time(), formatted)
            return formatted
        except FileNotFoundError as exc:
            return (
                "❌ P-KG 知识库尚未初始化。\n"
                "请先运行: python3 scripts/build_pkg_vectorstore.py\n"
                f"详细错误: {exc}"
            )
        except ValueError as exc:
            return f"❌ 配置错误: {exc}"
        except Exception as exc:  # pragma: no cover
            return f"❌ 查询失败: {exc}"


from app.agents.tools import register_tool

register_tool(PKGTool())
