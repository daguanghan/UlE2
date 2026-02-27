from __future__ import annotations

import os
from pathlib import Path
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass
class Settings:
    database_url: Optional[str] = os.environ.get("DATABASE_URL")
    redis_url: Optional[str] = os.environ.get("REDIS_URL")
    litellm_api_key: Optional[str] = os.environ.get("LITELLM_API_KEY")
    litellm_model: str = os.environ.get("LITELLM_MODEL", "gpt-4.1-mini")
    langfuse_public_key: Optional[str] = os.environ.get("LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: Optional[str] = os.environ.get("LANGFUSE_SECRET_KEY")
    langfuse_host: Optional[str] = os.environ.get("LANGFUSE_HOST")
    supabase_url: Optional[str] = os.environ.get("SUPABASE_URL")
    supabase_anon_key: Optional[str] = os.environ.get("SUPABASE_ANON_KEY")
    supabase_service_role_key: Optional[str] = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    supabase_auth_url: Optional[str] = os.environ.get("SUPABASE_AUTH_URL")
    admin_access_token: Optional[str] = os.environ.get("ADMIN_ACCESS_TOKEN")
    invite_admin_key: Optional[str] = os.environ.get("INVITE_ADMIN_KEY")
    invite_admin_email: Optional[str] = os.environ.get("INVITE_ADMIN_EMAIL")
    invite_redirect_url: Optional[str] = os.environ.get("INVITE_REDIRECT_URL")
    invite_codes_file: Optional[str] = os.environ.get("INVITE_CODES_FILE")
    invite_codes_count: int = int(os.environ.get("INVITE_CODES_COUNT", "1000"))
    require_auth: bool = os.environ.get("FEATURE_REQUIRE_AUTH", "true").lower() == "true"
    app_smtp_host: Optional[str] = os.environ.get("APP_SMTP_HOST")
    app_smtp_port: int = int(os.environ.get("APP_SMTP_PORT", "465"))
    app_smtp_user: Optional[str] = os.environ.get("APP_SMTP_USER")
    app_smtp_pass: Optional[str] = os.environ.get("APP_SMTP_PASS")
    app_smtp_from: Optional[str] = os.environ.get("APP_SMTP_FROM")
    enable_invite_api: bool = os.environ.get("FEATURE_INVITE_API", "true").lower() == "true"
    enable_agents_api: bool = os.environ.get("FEATURE_AGENTS_API", "true").lower() == "true"
    enable_health_api: bool = os.environ.get("FEATURE_HEALTH_API", "true").lower() == "true"
    enable_jobs_api: bool = os.environ.get("FEATURE_JOBS_API", "true").lower() == "true"
    enable_literature_api: bool = os.environ.get("FEATURE_LIT_API", "true").lower() == "true"
    enable_patents_api: bool = os.environ.get("FEATURE_PATENTS_API", "true").lower() == "true"
    enable_roadmap_api: bool = os.environ.get("FEATURE_ROADMAP_API", "true").lower() == "true"
    enable_dreamcreator_api: bool = os.environ.get("FEATURE_DREAMCREATOR_API", "true").lower() == "true"


def get_settings() -> Settings:
    return Settings()
