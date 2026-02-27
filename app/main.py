import asyncio
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse, urljoin
from uuid import uuid4

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AnyHttpUrl, BaseModel, Field, validator

from crawl4ai import AsyncWebCrawler, CacheMode, CrawlerRunConfig
from app.config import get_settings
from app import routers as api_routers
from app.deps import get_crawler as get_shared_crawler
from app.deps import get_langfuse, get_llm_client, get_pg_pool, get_cache
from app.services.invites_store import InMemoryInvitesStore, PostgresInvitesStore
from app.services.invite_codes import InviteCodesStore, FileInviteCodesStore, ensure_codes_file
from app.provider_registry import load_provider_registry
from app.services.jobs_store import InMemoryJobStore, PostgresJobStore
from app.services.dreamcreator_seed import seed_inmemory_store
from app.services.dreamcreator_store import InMemoryDreamCreatorStore, PostgresDreamCreatorStore
from app.utils.logging_config import setup_logging
from app.middleware.rate_limiter import RateLimiter

BASE_DIR = Path(__file__).resolve().parent.parent
RESULTS_DIR = BASE_DIR / "results" / "web"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR = Path(__file__).resolve().parent / "static"


# Predefined sites per region
SITE_MAP: Dict[str, List[str]] = {
    "uk": [
        "https://www.jobs.ac.uk/search/?keywords=professor&locations=UK",
        "https://www.timeshighereducation.com/unijobs/listings/united-kingdom/?keywords=professor",
        "https://www.findaphd.com/phds/?Keywords=professor",
    ],
    "nordic": [
        "https://www.universitypositions.eu/jobs",
        "https://www.jobbnorge.no/en/available-jobs",
        "https://euraxess.ec.europa.eu/jobs/search?keywords=&locations=Sweden%2CNorway%2CDenmark%2CFinland",
    ],
    "usa": [
        "https://www.higheredjobs.com/faculty/search.cfm?JobCat=27",
        "https://jobs.chronicle.com/jobs/?keywords=professor",
        "https://academicjobsonline.org/ajo?joblist-0-0-0=1",
    ],
    "anz": [  # Australia & New Zealand
        "https://www.seek.com.au/academic-jobs",
        "https://www.uniroles.com.au/",
        "https://www.timeshighereducation.com/unijobs/listings/australia/?keywords=professor",
    ],
    "germany": [
        "https://www.academics.com/jobs/professor",
        "https://www.phdgermany.de/phdgermany/search?sortBy=publicationDate",
        "https://www.euraxess.de/jobs/search?keywords=professor",
    ],
}

ALLOWED_REGIONS = set(SITE_MAP.keys())
SITE_REGION_BY_URL: Dict[str, str] = {}
for region, urls in SITE_MAP.items():
    for u in urls:
        SITE_REGION_BY_URL[u] = region


class CrawlRequest(BaseModel):
    keywords: Optional[str] = Field(
        None, description="Keywords to search (optional, used for tagging results)"
    )
    job_level: Optional[str] = Field(
        None, description="Job level filter / label: PhD, Post-Doc, Assist Prof, Assoc. Prof, Full Prof"
    )
    regions: List[str] = Field(
        default_factory=lambda: ["uk", "nordic", "usa", "anz", "germany"],
        description="Regions to crawl",
    )
    site_urls: List[AnyHttpUrl] = Field(
        default_factory=list, description="Specific job sites to crawl (overrides region defaults if provided)"
    )
    custom_urls: List[AnyHttpUrl] = Field(
        default_factory=list, description="Optional custom URLs to crawl"
    )

    @validator("regions")
    def validate_regions(cls, regions: List[str]) -> List[str]:
        if not regions and not len(regions):
            raise ValueError("At least one region is required")
        invalid = [r for r in regions if r not in ALLOWED_REGIONS]
        if invalid:
            raise ValueError(f"Unsupported regions: {', '.join(invalid)}")
        return regions


data_columns = [
    "title",
    "institution",
    "location",
    "department",
    "deadline",
    "job_type",
    "job_level",
    "url",
    "region",
    "source_site",
    "crawled_at",
    "description",
    "keywords",
]

EXCEL_COLUMNS = [
    "Priority",
    "Country",
    "University",
    "Position",
    "Deadline",
    "Match",
    "Status",
    "Apply Link",
    "Notes",
]

REGION_TO_COUNTRY = {
    "uk": "United Kingdom",
    "nordic": "Nordic",
    "usa": "United States",
    "anz": "Australia/New Zealand",
    "germany": "Germany",
    "custom": "",
}


@dataclass
class JobRecord:
    job_id: str
    status: str = "queued"
    keywords: Optional[str] = None
    regions: List[str] = field(default_factory=list)
    custom_urls: List[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    error: Optional[str] = None
    results: List[Dict] = field(default_factory=list)
    files: Dict[str, str] = field(default_factory=dict)

    def to_public(self) -> Dict:
        data = asdict(self)
        # Convert datetimes to isoformat for JSON safety
        for key in ["created_at", "started_at", "finished_at"]:
            if data.get(key):
                data[key] = data[key].isoformat()
        return data


app = FastAPI(title="Crawl4AI Academic Jobs Web API", version="0.1.0")
app.state.jobs: Dict[str, JobRecord] = {}
app.state.tasks: Dict[str, asyncio.Task] = {}

# Allow local dev; tighten in production
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"]
    ,
    allow_headers=["*"],
)
app.add_middleware(RateLimiter, requests_per_minute=60)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

settings = get_settings()
app.state.settings = settings


@app.on_event("startup")
async def startup_resources():
    setup_logging(log_level="INFO", json_format=True)
    # Lightweight initialization: avoid startup failure due to missing env
    app.state.llm = get_llm_client()
    app.state.langfuse = get_langfuse()
    app.state.providers = load_provider_registry()
    app.state.cache = get_cache()
    # Postgres connection pool: only created when DATABASE_URL is provided
    if settings.database_url:
        app.state.pg_pool = await get_pg_pool()
    codes_path = Path(settings.invite_codes_file or (BASE_DIR / "matierals" / "invite_codes.txt"))
    codes = ensure_codes_file(codes_path, settings.invite_codes_count)
    if getattr(app.state, "pg_pool", None):
        app.state.jobs_store = PostgresJobStore(app.state.pg_pool)
        app.state.invites_store = PostgresInvitesStore(app.state.pg_pool)
        await app.state.invites_store.ensure_schema()
        app.state.invite_codes_store = InviteCodesStore(app.state.pg_pool)
        await app.state.invite_codes_store.ensure_schema()
        await app.state.invite_codes_store.seed_codes(codes)
        app.state.dreamcreator_store = PostgresDreamCreatorStore(app.state.pg_pool)
        await app.state.dreamcreator_store.ensure_schema()
    else:
        app.state.jobs_store = InMemoryJobStore()
        app.state.invites_store = InMemoryInvitesStore()
        used_path = BASE_DIR / "matierals" / "invite_codes_used.txt"
        app.state.invite_codes_store = FileInviteCodesStore(codes_path, used_path)
        app.state.dreamcreator_store = InMemoryDreamCreatorStore()
        await seed_inmemory_store(app.state.dreamcreator_store)
    app.state.jobs_subscriptions = []
    # Shared crawler: reusable to avoid frequent browser launches
    app.state.shared_crawler = get_shared_crawler()


# Register new routes (backward compatible with /api/*)
if settings.enable_literature_api:
    app.include_router(api_routers.literature.router)
if settings.enable_jobs_api:
    app.include_router(api_routers.jobs.router)
if settings.enable_agents_api:
    app.include_router(api_routers.agents.router)
if settings.enable_invite_api:
    app.include_router(api_routers.invites.router)
if settings.enable_health_api:
    app.include_router(api_routers.health.router)
if settings.enable_patents_api:
    app.include_router(api_routers.patents.router)
if settings.enable_roadmap_api:
    app.include_router(api_routers.roadmap.router)
if settings.enable_dreamcreator_api:
    app.include_router(api_routers.dreamcreator.router)


def normalize_link(base: str, href: str) -> Optional[str]:
    if not href:
        return None
    href = href.strip()
    if href.startswith("javascript") or href.startswith("#"):
        return None
    try:
        return urljoin(base, href)
    except Exception:
        return None


def looks_like_job_link(href: str, text: str) -> bool:
    target_tokens = [
        "job",
        "jobs",
        "position",
        "vacancy",
        "faculty",
        "professor",
        "lectur",
        "postdoc",
        "phd",
        "research",
        "career",
    ]
    lower_href = href.lower() if href else ""
    lower_text = text.lower() if text else ""
    noise_tokens = ["login", "signin", "signup", "register", "auth", "account", "cookie", "privacy"]
    if any(nt in lower_href for nt in noise_tokens):
        return False
    if re.search(r"\.(png|jpg|jpeg|gif|svg|css|js|ico|xml|mp4|webp|bmp|tiff)(?:\?|$)", lower_href):
        return False
    if "search" in lower_href and "job/" not in lower_href:
        return False
    return ("/job/" in lower_href) or any(tok in lower_href for tok in target_tokens) or any(tok in lower_text for tok in target_tokens)


def parse_fields_from_markdown(md: str, result_metadata: Optional[Dict], url: str) -> Dict[str, str]:
    lines = [ln.strip() for ln in md.splitlines() if ln.strip()]
    title = None
    institution = ""
    location = ""
    deadline = ""
    job_type = ""

    if result_metadata and isinstance(result_metadata, dict):
        title = result_metadata.get("title") or None

    if not title:
        for ln in lines:
            if ln.startswith("#"):
                title = ln.lstrip("# ").strip()
                break

    def match_label(prefixes: List[str]) -> str:
        pat = re.compile(rf"^(?:{'|'.join(prefixes)})\s*[:：]\s*(.+)$", re.IGNORECASE)
        for ln in lines[:80]:
            m = pat.match(ln)
            if m:
                return m.group(1).strip()
        return ""

    institution = match_label(["institution", "university", "employer", "organization", "college", "school", "department"])
    location = match_label(["location", "city", "country", "place"])
    deadline = match_label(["deadline", "closing date", "apply by", "application deadline"])
    job_type = match_label(["job type", "position", "title", "role", "rank"])

    if not location:
        for ln in lines[:120]:
            if re.search(r"(UK|United Kingdom|London|Manchester|Birmingham|Oxford|Cambridge|Scotland|Wales|Northern Ireland)", ln, re.IGNORECASE):
                location = ln.strip()
                break
            if re.search(r"(USA|United States|US|NY|CA|TX|MA|IL|WA)", ln, re.IGNORECASE):
                location = ln.strip()
                break
            if re.search(r"(Australia|Sydney|Melbourne|Brisbane|Perth|New Zealand|Auckland|Wellington)", ln, re.IGNORECASE):
                location = ln.strip()
                break
            if re.search(r"(Germany|Berlin|Munich|Hamburg|Frankfurt)", ln, re.IGNORECASE):
                location = ln.strip()
                break
            if re.search(r"(Sweden|Norway|Denmark|Finland|Stockholm|Oslo|Copenhagen|Helsinki)", ln, re.IGNORECASE):
                location = ln.strip()
                break

    if not title:
        parsed = urlparse(url)
        title = parsed.hostname or url

    return {
        "title": title.strip() if title else "",
        "institution": institution,
        "location": location,
        "deadline": deadline,
        "job_type": job_type,
    }


async def crawl_single_detail(
    crawler: AsyncWebCrawler, url: str, region: str, keywords: Optional[str], job_level: Optional[str]
) -> Dict:
    config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        page_timeout=60_000,
        wait_for="body",
        remove_overlay_elements=True,
    )

    result = await crawler.arun(url=url, config=config)

    if not result.success:
        raise RuntimeError(result.error_message or "crawl failed")

    markdown = result.markdown or ""
    fields = parse_fields_from_markdown(markdown, result.metadata if hasattr(result, "metadata") else None, url)
    excerpt = markdown[:500].replace("\n", " ") if markdown else ""
    crawled_at = datetime.utcnow().isoformat()
    source_site = urlparse(url).hostname or ""

    return {
        "title": fields.get("title", ""),
        "institution": fields.get("institution", ""),
        "location": fields.get("location", ""),
        "department": "",
        "deadline": fields.get("deadline", ""),
        "job_type": fields.get("job_type", ""),
        "job_level": job_level or "",
        "url": url,
        "region": region,
        "source_site": source_site,
        "crawled_at": crawled_at,
        "description": excerpt,
        "keywords": keywords or "",
    }


async def crawl_listing_with_details(
    crawler: AsyncWebCrawler, listing_url: str, region: str, keywords: Optional[str], job_level: Optional[str]
) -> List[Dict]:
    config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        page_timeout=60_000,
        wait_for="body",
        remove_overlay_elements=True,
    )

    result = await crawler.arun(url=listing_url, config=config)
    if not result.success:
        raise RuntimeError(result.error_message or "listing crawl failed")

    candidates: List[Tuple[str, str]] = []

    link_objs = []
    if hasattr(result, "links") and result.links:
        link_objs = result.links
    elif hasattr(result, "links_flat"):
        link_objs = result.links_flat  # type: ignore[attr-defined]

    listing_host = urlparse(listing_url).hostname or ""

    for lk in link_objs:
        href = None
        text = ""
        if isinstance(lk, dict):
            href = lk.get("href") or lk.get("url")
            text = lk.get("text") or lk.get("title") or ""
        else:
            href = getattr(lk, "href", None)
            text = getattr(lk, "text", "")
        norm = normalize_link(listing_url, href)
        if norm and looks_like_job_link(norm, text):
            candidates.append((norm, text))

    if not candidates and result.markdown:
        md = result.markdown
        for m in re.findall(r"\[(.*?)\]\((https?://[^)]+)\)", md):
            text, href = m
            norm = normalize_link(listing_url, href)
            if norm and looks_like_job_link(norm, text):
                candidates.append((norm, text))
        for href in re.findall(r"https?://\S+", md):
            norm = normalize_link(listing_url, href)
            if norm and looks_like_job_link(norm, ""):
                candidates.append((norm, ""))

    seen = set()
    deduped: List[str] = []
    for href, _ in candidates:
        if href in seen:
            continue
        seen.add(href)
        deduped.append(href)

    deduped = [u for u in deduped if not re.search(r"\.(png|jpg|jpeg|gif|svg|css|js|ico|xml|mp4|webp|bmp|tiff)(?:\?|$)", u.lower())]
    deduped = deduped[:15]  # cap per site for speed

    records: List[Dict] = []
    for link in deduped:
        try:
            detail = await crawl_single_detail(crawler, link, region, keywords, job_level)
            records.append(detail)
        except Exception as exc:  # noqa: BLE001
            records.append(
                {
                    "title": f"Failed: {link}",
                    "institution": "",
                    "location": "",
                    "department": "",
                    "deadline": "",
                    "job_type": "",
                    "job_level": job_level or "",
                    "url": link,
                    "region": region,
                    "source_site": urlparse(link).hostname or "",
                    "crawled_at": datetime.utcnow().isoformat(),
                    "description": f"Error: {exc}",
                    "keywords": keywords or "",
                }
            )
        await asyncio.sleep(0.5)

    if not records:
        # fallback: keep a single listing record so we never return empty
        listing_fields = parse_fields_from_markdown(result.markdown or "", result.metadata if hasattr(result, "metadata") else None, listing_url)
        records.append(
            {
                "title": listing_fields.get("title", "") or f"Listing: {urlparse(listing_url).hostname}",
                "institution": listing_fields.get("institution", ""),
                "location": listing_fields.get("location", ""),
                "department": "",
                "deadline": listing_fields.get("deadline", ""),
                "job_type": listing_fields.get("job_type", ""),
                "job_level": job_level or "",
                "url": listing_url,
                "region": region,
                "source_site": urlparse(listing_url).hostname or "",
                "crawled_at": datetime.utcnow().isoformat(),
                "description": (result.markdown or "")[:500].replace("\n", " "),
                "keywords": keywords or "",
            }
        )

    return records


async def run_job(job_id: str, payload: CrawlRequest):
    job = app.state.jobs[job_id]
    job.status = "running"
    job.started_at = datetime.utcnow()

    selected_urls: List[Tuple[str, str]] = []

    # If explicit site URLs provided, use them (map to region if known)
    if payload.site_urls:
        for url in payload.site_urls:
            u = str(url)
            region = SITE_REGION_BY_URL.get(u, "custom")
            selected_urls.append((region, u))
    else:
        # Fall back to region defaults
        for region in payload.regions:
            for site_url in SITE_MAP.get(region, []):
                selected_urls.append((region, site_url))

    for url in payload.custom_urls:
        selected_urls.append(("custom", str(url)))

    if not selected_urls:
        raise RuntimeError("No URLs selected to crawl")

    results: List[Dict] = []

    try:
        async with AsyncWebCrawler(browser_type="chromium", headless=True) as crawler:
            for region, url in selected_urls:
                try:
                    batch = await crawl_listing_with_details(crawler, url, region, payload.keywords, payload.job_level)
                    results.extend(batch)
                except Exception as exc:  # noqa: BLE001
                    results.append(
                        {
                            "title": f"Failed: {url}",
                            "url": url,
                            "region": region,
                            "source_site": urlparse(url).hostname or "",
                            "crawled_at": datetime.utcnow().isoformat(),
                            "description": f"Error: {exc}",
                            "department": "",
                            "deadline": "",
                            "job_type": "",
                            "job_level": payload.job_level or "",
                            "institution": "",
                            "location": "",
                            "keywords": payload.keywords or "",
                        }
                    )
                await asyncio.sleep(1)  # polite delay
    except Exception as exc:  # noqa: BLE001
        job.status = "failed"
        job.error = str(exc)
        job.finished_at = datetime.utcnow()
        job.duration_ms = int((job.finished_at - job.started_at).total_seconds() * 1000)
        job.results = results
        return

    # Persist results (JSON for API, Excel for user-facing sheet)
    timestamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    json_path = RESULTS_DIR / f"{job_id}.json"

    def simplify_host(u: str) -> str:
        try:
            host = urlparse(u).hostname or "site"
            return host.replace("www.", "")
        except Exception:
            return "site"

    first_region = selected_urls[0][0] if selected_urls else ""
    single_region = first_region if len({r for r, _ in selected_urls}) == 1 else "multi"
    country_label = REGION_TO_COUNTRY.get(single_region, "multi") or "multi"
    site_label = "multi"
    if selected_urls:
        if len(selected_urls) == 1:
            site_label = simplify_host(selected_urls[0][1])
        else:
            site_label = "multi"
    if not selected_urls and payload.custom_urls:
        site_label = "custom"

    safe_country = country_label.replace("/", "_") or "multi"
    safe_site = site_label.replace("/", "_") or "site"
    xlsx_name = f"{safe_country}-{safe_site}-{timestamp}.xlsx"
    xlsx_path = RESULTS_DIR / xlsx_name

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    df = pd.DataFrame(results)
    for col in data_columns:
        if col not in df.columns:
            df[col] = ""
    df = df[data_columns]

    def to_excel_row(row: pd.Series) -> Dict[str, str]:
        region = row.get("region", "") or ""
        country = REGION_TO_COUNTRY.get(region, "")
        notes_parts = []
        if row.get("description"):
            notes_parts.append(str(row["description"]))
        if row.get("location"):
            notes_parts.append(f"Location: {row['location']}")
        if row.get("job_type"):
            notes_parts.append(f"Type: {row['job_type']}")
        if row.get("job_level"):
            notes_parts.append(f"Level: {row['job_level']}")
        notes = " | ".join(notes_parts)
        return {
            "优先级": "",  # user to fill
            "国家": country,
            "大学": row.get("institution", ""),
            "职位名称": row.get("title", ""),
            "截止日期": row.get("deadline", ""),
            "匹配度": "",  # user to fill later
            "验证状态": "",  # user to fill later
            "申请链接": row.get("url", ""),
            "备注": notes,
        }

    excel_rows = [to_excel_row(r) for _, r in df.iterrows()]
    df_out = pd.DataFrame(excel_rows, columns=EXCEL_COLUMNS)
    df_out.to_excel(xlsx_path, index=False)

    format_excel(xlsx_path)

    job.status = "success"
    job.finished_at = datetime.utcnow()
    job.duration_ms = int((job.finished_at - job.started_at).total_seconds() * 1000)
    job.results = results
    job.files = {"json": str(json_path), "xlsx": str(xlsx_path)}


@app.get("/")
async def serve_index():
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="index.html missing")
    return FileResponse(
        index_path,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api/sites")
async def list_sites():
    return {"regions": SITE_MAP}


def format_excel(path: Path):
    wb = load_workbook(path)
    ws = wb.active

    header_font = Font(bold=True)
    wrap = Alignment(wrap_text=True, vertical="top")
    for cell in ws[1]:
        cell.font = header_font
        cell.alignment = wrap

    max_col_width = {col: 0 for col in range(1, ws.max_column + 1)}
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=ws.max_column):
        for cell in row:
            val = "" if cell.value is None else str(cell.value)
            max_col_width[cell.col_idx] = max(max_col_width[cell.col_idx], len(val))

    headers = [cell.value for cell in ws[1]]
    for col_idx, width in max_col_width.items():
        col_letter = get_column_letter(col_idx)
        header_val = headers[col_idx - 1] if col_idx - 1 < len(headers) else ""
        cap = 80 if header_val in {"Notes"} else 50
        adjusted = min(cap, width + 2)
        ws.column_dimensions[col_letter].width = adjusted

    wrap_cols = {"Notes"}
    wrap_indices = [i + 1 for i, h in enumerate(headers) if h and h in wrap_cols]
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, max_col=ws.max_column):
        for cell in row:
            if cell.col_idx in wrap_indices:
                cell.alignment = wrap

    ws.freeze_panes = "A2"
    wb.save(path)


@app.post("/api/crawl")
async def start_crawl(payload: CrawlRequest):
    if not payload.regions and not payload.custom_urls:
        raise HTTPException(status_code=400, detail="Select at least one region or URL")

    job_id = uuid4().hex
    job = JobRecord(
        job_id=job_id,
        keywords=payload.keywords,
        regions=payload.regions,
        custom_urls=[str(u) for u in payload.custom_urls],
    )
    app.state.jobs[job_id] = job

    task = asyncio.create_task(run_job(job_id, payload))
    app.state.tasks[job_id] = task

    return {"job_id": job_id, "status": job.status}


@app.get("/api/job/{job_id}")
async def job_status(job_id: str):
    job = app.state.jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.to_public()


@app.get("/api/job/{job_id}/results")
async def job_results(job_id: str):
    job = app.state.jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.results


@app.get("/api/job/{job_id}/download.xlsx")
async def job_download(job_id: str):
    job = app.state.jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    xlsx_path = job.files.get("xlsx") if job.files else None
    if not xlsx_path or not Path(xlsx_path).exists():
        raise HTTPException(status_code=404, detail="No Excel file for this job")
    return FileResponse(xlsx_path, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/api/health")
async def health():
    return {"status": "ok", "jobs": len(app.state.jobs)}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
