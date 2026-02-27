# Crawl4AI Academic Jobs Web App - Product & Tech Spec (v0.1)

## 1. Goals
- Provide a web UI to search and crawl academic job postings (UK, Nordic, US initially).
- Allow keyword+site selection, run crawl jobs, view results, download Excel.
- Keep legal/ethical: respect robots.txt, rate limits, and ToS.
- Be deployable first locally, later on www.ultraevolve.com.

## 2. Personas & Use Cases
- Researcher/academic: search "professor" roles by region, export to Excel.
- Ops assistant: schedule or re-run saved searches, dedupe results.
- Admin: monitor job runs, view logs/errors.

## 3. MVP Scope (Phase 1)
- Auth: simple shared secret/token (env-based) or no-auth for local.
- Inputs: keyword(s), region/site selection (predefined lists), optional single custom URL.
- Actions: start crawl job; show job status; view latest results.
- Outputs: table view + download Excel (XLSX) and JSON.
- Rate limiting: polite delays (2-3s) and per-site concurrency = 1.
- Storage: local filesystem for results; metadata in lightweight DB (SQLite) or JSONL.

## 4. Nice-to-have (Phase 2+)
- Scheduled jobs; saved searches; diffing new vs old results.
- Proxy support and rotating user agents.
- CAPTCHA handling hooks (no bundled solver).
- Multi-user auth (OIDC) when deployed to www.ultraevolve.com.
- Dashboard charts (success/fail counts, per-site latency).

## 5. Tech Stack (proposed)
- Backend: FastAPI (Python) + existing Crawl4AI scripts.
- Workers: Async tasks with asyncio; simple in-process queue for MVP.
- Frontend: React (Vite) or Next.js minimal UI (form + results table + downloads).
- Excel export: pandas or openpyxl.
- Packaging: uv/poetry or pip + requirements.txt; keep under .venv.

## 6. Data Model (initial)
- JobResult: title, institution, location, department?, deadline?, job_type, description?, url, crawled_at, source_site, region.
- CrawlJob: id, keywords, sites, status (queued/running/success/fail), started_at, finished_at, duration_ms, error.
- Files: markdown_path, json_path, xlsx_path.
- Config: predefined sites per region (reuse from scripts/jobs/academic_job_crawler.py).

## 7. API (draft)
- POST /api/crawl
  - body: {keywords: string, regions: ["uk"|"nordic"|"usa"], custom_urls?: [string]}
  - response: job_id
- GET /api/job/{job_id}
  - returns status, summary counts, download links
- GET /api/job/{job_id}/results
  - returns JSON results
- GET /api/job/{job_id}/download.xlsx
- GET /api/sites
  - returns predefined site lists
- Health: GET /api/health

## 8. Flow (MVP)
1) User opens web UI; fetches /api/sites to populate selectors.
2) User enters keywords and selects regions/sites; submits.
3) Backend enqueues job; returns job_id.
4) Worker runs Crawl4AI across selected sites (sequential per site, polite delay).
5) Results stored as JSON + Markdown; Excel generated; job status updated.
6) UI polls /api/job/{job_id}; once done, shows table and download link.

## 9. Excel Format (draft)
- Sheet: "jobs"
- Columns: Title, Institution, Location, Department, Deadline, Job Type, URL, Region, Source Site, Crawled At, Description (truncated to 500 chars).
- Auto-width and header row bold; keep UTF-8 text.

## 10. Security & Compliance
- Respect robots.txt and site ToS; allow per-site disable flag.
- Add rate limit + user-agent string identifying crawler with contact email.
- No stored credentials; API key (if any) via env only.
- CORS restricted (for localhost during dev).

## 11. Deployment Stages
- Stage A (local dev): FastAPI + Vite on localhost, single process queue.
- Stage B (staging): containerize; SQLite persisted volume; behind simple auth.
- Stage C (prod on ultraevolve.com): HTTPS, reverse proxy (nginx), optional OIDC, background workers (e.g., Celery or Arq) if load grows.

## 12. Testing
- Unit: site selection, job payload validation, Excel generator.
- Integration: end-to-end crawl against 1-2 public pages (stable URLs), status polling.
- Contract: API schema via OpenAPI; frontend uses typed client.

## 13. Open Questions (to confirm with you)
- Do we need multi-user auth now, or is a shared token enough for MVP?
- Preferred frontend stack: Vite+React or Next.js?
- Hosting constraints for ultraevolve.com (server type, HTTPS termination)?
- Any specific sites/keywords beyond current defaults?

## 14. Next Steps (proposed)
1) Confirm the spec above (auth choice, frontend choice, hosting constraints).
2) Implement Stage A locally:
   - Scaffold FastAPI backend with the APIs above.
   - Wrap existing crawler functions into job runner with queue + polite delays.
   - Add Excel export and file storage under results/.
   - Minimal frontend with form + job status + table + download link.
3) Demo locally; iterate; then plan deployment steps for ultraevolve.com.
