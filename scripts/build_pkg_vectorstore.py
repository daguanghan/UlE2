#!/usr/bin/env python3
"""
构建 P-KG 文档知识库向量索引
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


def build_vectorstore() -> None:
    from langchain_community.document_loaders import DirectoryLoader, TextLoader
    from langchain.text_splitter import RecursiveCharacterTextSplitter
    from langchain_openai import OpenAIEmbeddings
    from langchain_community.vectorstores import FAISS

    docs_path = Path(__file__).parent.parent / "matierals"

    print("📂 加载文档...")
    loader = DirectoryLoader(
        str(docs_path),
        glob="**/*.md",
        loader_cls=TextLoader,
        loader_kwargs={"encoding": "utf-8"},
    )
    documents = loader.load()
    print(f"✅ 加载了 {len(documents)} 个文档")

    print("✂️ 分块处理...")
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        length_function=len,
        separators=["\n## ", "\n### ", "\n\n", "\n", " ", ""],
    )
    chunks = splitter.split_documents(documents)
    print(f"✅ 生成了 {len(chunks)} 个文本块")

    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("LITELLM_API_KEY")
    if not api_key:
        raise RuntimeError("未找到 OPENAI_API_KEY 或 LITELLM_API_KEY")

    print("🧮 生成向量嵌入...")
    embeddings = OpenAIEmbeddings(api_key=api_key, model="text-embedding-3-small")

    print("🔨 构建 FAISS 索引...")
    vectorstore = FAISS.from_documents(chunks, embeddings)

    output_path = Path(__file__).parent.parent / "vectorstore" / "pkg_knowledge_base"
    output_path.parent.mkdir(exist_ok=True)
    vectorstore.save_local(str(output_path))

    print(f"✅ 向量库已保存至: {output_path}")


def test_retrieval() -> None:
    from langchain_community.vectorstores import FAISS
    from langchain_openai import OpenAIEmbeddings

    output_path = Path(__file__).parent.parent / "vectorstore" / "pkg_knowledge_base"
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("LITELLM_API_KEY")
    embeddings = OpenAIEmbeddings(api_key=api_key, model="text-embedding-3-small")
    vectorstore = FAISS.load_local(
        str(output_path), embeddings, allow_dangerous_deserialization=True
    )

    print("\n🧪 测试检索...")
    queries = [
        "多智能体平台的技术架构是什么？",
        "LangGraph 和 CrewAI 有什么区别？",
        "如何实现并行执行？",
    ]
    for query in queries:
        print(f"\n❓ 查询: {query}")
        results = vectorstore.similarity_search(query, k=2)
        for idx, doc in enumerate(results, 1):
            print(f"   [{idx}] {Path(doc.metadata.get('source', 'unknown')).name}")
            print(f"       {doc.page_content[:200]}...")


if __name__ == "__main__":
    print("🚀 开始构建 P-KG 知识库向量索引\n")
    try:
        build_vectorstore()
        test_retrieval()
        print("\n✨ 知识库构建完成")
    except Exception as exc:
        print(f"\n❌ 构建失败: {exc}")
        sys.exit(1)
