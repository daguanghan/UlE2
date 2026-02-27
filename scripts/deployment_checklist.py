#!/usr/bin/env python3
"""
Generate deployment readiness checklist.

Usage:
  python3 scripts/deployment_checklist.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


def check_environment() -> bool:
    required_vars = [
        ("TAVILY_API_KEY", "Tavily search API"),
        ("LITELLM_API_KEY", "LLM API key"),
        ("OPENAI_API_KEY", "OpenAI embeddings"),
        ("DATABASE_URL", "Postgres connection"),
    ]
    optional_vars = [
        ("SEMANTIC_SCHOLAR_API_KEY", "Semantic Scholar"),
        ("PATENTSVIEW_API_KEY", "PatentsView"),
    ]

    print("Environment variables")
    print("=" * 60)
    missing = []
    for key, desc in required_vars:
        if os.environ.get(key):
            print(f"OK  {key} - {desc}")
        else:
            print(f"MISS {key} - {desc}")
            missing.append(key)
    print("\nOptional:")
    for key, desc in optional_vars:
        if os.environ.get(key):
            print(f"OK  {key} - {desc}")
        else:
            print(f"WARN {key} - {desc}")
    return len(missing) == 0


def check_vectorstore() -> bool:
    print("\nP-KG vectorstore")
    print("=" * 60)
    path = Path(__file__).parent.parent / "vectorstore" / "pkg_knowledge_base"
    if path.exists():
        total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
        print(f"OK  {path} ({total / 1024 / 1024:.2f} MB)")
        return True
    print(f"MISS {path}")
    print("Run: python3 scripts/build_pkg_vectorstore.py")
    return False


def check_database_tables() -> bool:
    print("\nDatabase tables")
    print("=" * 60)
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("MISS DATABASE_URL is not set")
        return False

    try:
        import psycopg
    except Exception as exc:
        print(f"MISS psycopg not available: {exc}")
        return False

    required = [
        "agent_conversations",
        "user_tool_trust",
        "mcp_tools",
        "user_agents",
    ]

    try:
        with psycopg.connect(database_url) as conn:
            with conn.cursor() as cur:
                ok = True
                for table in required:
                    cur.execute(
                        "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = %s)",
                        (table,),
                    )
                    exists = cur.fetchone()[0]
                    if exists:
                        print(f"OK  {table}")
                    else:
                        print(f"MISS {table}")
                        ok = False
                return ok
    except Exception as exc:
        print(f"MISS database check failed: {exc}")
        return False


def generate_checklist() -> None:
    print("=" * 60)
    print("UltraEvolve deployment checklist")
    print("=" * 60)

    checks = [
        ("Environment variables", check_environment()),
        ("Vectorstore", check_vectorstore()),
        ("Database tables", check_database_tables()),
    ]

    print("\nSummary")
    print("=" * 60)
    passed = sum(1 for _, ok in checks if ok)
    total = len(checks)
    print(f"Passed: {passed}/{total}")
    if passed == total:
        print("All checks passed. Ready to deploy.")
    else:
        print("Some checks failed. Fix and re-run.")

    print("\nFinal pre-deploy checklist:")
    print("[ ] Production env vars configured")
    print("[ ] Vectorstore uploaded to server")
    print("[ ] Database tables created")
    print("[ ] RLS policies reviewed")
    print("[ ] Integration tests passed")
    print("[ ] Logs/monitoring configured")
    print("[ ] Backup strategy prepared")
    print("[ ] Domain/SSL configured")


if __name__ == "__main__":
    generate_checklist()
