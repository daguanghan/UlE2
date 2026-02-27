from __future__ import annotations

import re
from typing import Any, Dict, List
from urllib.parse import quote_plus

REGION_ALIASES = {
    "uk": "uk",
    "united kingdom": "uk",
    "eu": "eu",
    "europe": "eu",
    "nordic": "eu",
    "us": "us",
    "usa": "us",
    "anz": "anz",
    "australia": "anz",
    "new zealand": "anz",
    "germany": "germany",
    "international": "global",
    "global": "global",
}

SOURCE_ALIASES = {
    "euraxess.europa.eu": "euraxess.ec.europa.eu",
}


def normalize_source_name(name: str) -> str:
    value = (name or "").strip()
    return SOURCE_ALIASES.get(value, value)


def normalize_source_list(sources: List[str] | None) -> List[str]:
    return [normalize_source_name(s) for s in (sources or []) if s]

JOB_SITE_CATALOG = [
    {"name": "jobs.ac.uk", "label": "Jobs.ac.uk", "url": "https://www.jobs.ac.uk/search/?keywords=professor&locations=UK", "region": "uk"},
    {"name": "timeshighereducation.com", "label": "Times Higher Education", "url": "https://www.timeshighereducation.com/unijobs/listings/united-kingdom/?keywords=professor", "region": "uk"},
    {"name": "findaphd.com", "label": "FindAPhD", "url": "https://www.findaphd.com/phds/?Keywords=professor", "region": "uk"},
    {"name": "academicwork.com", "label": "Academic Work", "url": "https://www.academicwork.com/jobs?search=professor", "region": "eu"},
    {"name": "euraxess.ec.europa.eu", "label": "Euraxess", "url": "https://euraxess.ec.europa.eu/jobs/search?keywords=", "region": "eu"},
    {"name": "universitypositions.eu", "label": "UniversityPositions", "url": "https://www.universitypositions.eu/jobs", "region": "eu"},
    {"name": "jobbnorge.no", "label": "Jobbnorge", "url": "https://www.jobbnorge.no/en/available-jobs", "region": "eu"},
    {"name": "higheredjobs.com", "label": "HigherEdJobs", "url": "https://www.higheredjobs.com/faculty/search.cfm?JobCat=27", "region": "us"},
    {"name": "chroniclevitae.com", "label": "ChronicleVitae", "url": "https://chroniclevitae.com/job_search?job_search%5Bkeywords%5D=professor", "region": "us"},
    {"name": "academicjobsonline.org", "label": "AcademicJobsOnline (AJO)", "url": "https://academicjobsonline.org/ajo?joblist-0-0-0=1", "region": "us"},
    {"name": "seek.com.au", "label": "SEEK", "url": "https://www.seek.com.au/academic-jobs", "region": "anz"},
    {"name": "uniroles.com.au", "label": "UniRoles", "url": "https://www.uniroles.com.au/", "region": "anz"},
    {"name": "timeshighereducation.com.au", "label": "THE Australia", "url": "https://www.timeshighereducation.com/unijobs/listings/australia/?keywords=professor", "region": "anz"},
    {"name": "academics.com", "label": "Academics.com", "url": "https://www.academics.com/jobs/professor", "region": "germany"},
    {"name": "phdgermany.de", "label": "PhDGermany", "url": "https://www.phdgermany.de/phdgermany/search?sortBy=publicationDate", "region": "germany"},
    {"name": "euraxess.de", "label": "Euraxess DE", "url": "https://www.euraxess.de/jobs/search?keywords=professor", "region": "germany"},
    {"name": "nature.com", "label": "Nature Careers", "url": "https://www.nature.com/naturecareers/jobs/search?text=professor", "region": "global"},
    {"name": "science.org", "label": "Science Careers", "url": "https://www.science.org/careers/search?search_type=jobs&keywords=professor", "region": "global"},
]

DEFAULT_LISTING_SOURCES = [
    {k: v for k, v in site.items() if k in {"name", "url", "region"}}
    for site in JOB_SITE_CATALOG
]

SOURCE_REGION_MAP = {site["name"]: site["region"] for site in JOB_SITE_CATALOG}

REGION_SITE_PRESETS = {
    "eu": ["euraxess.ec.europa.eu", "universitypositions.eu"],
    "us": ["higheredjobs.com", "chroniclevitae.com"],
    "uk": ["jobs.ac.uk", "timeshighereducation.com"],
    "anz": ["seek.com.au", "timeshighereducation.com.au"],
    "germany": ["academics.com", "euraxess.de"],
    "global": ["nature.com", "science.org"],
}

JOB_SEARCH_TEMPLATES: Dict[str, Dict[str, str]] = {
    "uk": {
        "jobs.ac.uk": "https://www.jobs.ac.uk/search/?keywords={keyword}&locations=UK",
        "timeshighereducation.com": "https://www.timeshighereducation.com/unijobs/en-gb/listings/academic/?keywords={keyword}",
        "findaphd.com": "https://www.findaphd.com/phds/?Keywords={keyword}",
    },
    "eu": {
        "academicwork.com": "https://www.academicwork.com/jobs?search={keyword}",
        "euraxess.ec.europa.eu": "https://euraxess.ec.europa.eu/jobs/search?keywords={keyword}",
        "universitypositions.eu": "https://www.universitypositions.eu/jobs?query={keyword}",
        "jobbnorge.no": "https://www.jobbnorge.no/en/available-jobs?search={keyword}",
    },
    "us": {
        "higheredjobs.com": "https://www.higheredjobs.com/search/advanced_action.cfm?JobCat=27&Keyword={keyword}",
        "chroniclevitae.com": "https://chroniclevitae.com/job_search?job_search%5Bkeywords%5D={keyword}",
    },
    "anz": {
        "seek.com.au": "https://www.seek.com.au/{keyword}-jobs",
        "timeshighereducation.com.au": "https://www.timeshighereducation.com/unijobs/listings/australia/?keywords={keyword}",
    },
    "germany": {
        "academics.com": "https://www.academics.com/jobs/professor?search%5Btext%5D={keyword}",
        "euraxess.de": "https://www.euraxess.de/jobs/search?keywords={keyword}",
    },
    "global": {
        "nature.com": "https://www.nature.com/naturecareers/jobs/search?text={keyword}",
        "science.org": "https://www.science.org/careers/search?search_type=jobs&keywords={keyword}",
    },
}


def normalize_region(region: str) -> str:
    if not region:
        return ""
    return REGION_ALIASES.get(region.strip().lower(), region.strip().lower())


_KEYWORD_SPLIT_RE = re.compile(r"[，,;；/|、]+")


def _split_keywords(keywords: str) -> List[str]:
    if not keywords:
        return []
    normalized = _KEYWORD_SPLIT_RE.sub(",", keywords)
    parts = [p.strip() for p in normalized.split(",") if p.strip()]
    return parts or [keywords.strip()]


def build_keyword_sources(keywords: str, region: str, selected_sources: List[str] | None = None) -> List[Dict[str, Any]]:
    if not keywords:
        return []
    region_key = normalize_region(region)
    if region_key:
        selected_regions = [region_key]
    else:
        selected_regions = list(JOB_SEARCH_TEMPLATES.keys())
    sources: List[Dict[str, Any]] = []
    keyword_groups = _split_keywords(keywords)
    selected = {normalize_source_name(s) for s in (selected_sources or []) if s}
    include_global = False
    if not region_key or region_key == "global":
        include_global = True
    elif selected:
        include_global = any(SOURCE_REGION_MAP.get(name) == "global" for name in selected)
    if include_global and "global" not in selected_regions:
        selected_regions.append("global")
    for reg in selected_regions:
        templates = JOB_SEARCH_TEMPLATES.get(reg, {})
        for name, template in templates.items():
            if selected and name not in selected:
                continue
            for group in keyword_groups:
                keyword_encoded = quote_plus(group)
                sources.append(
                    {
                        "name": name,
                        "url": template.format(keyword=keyword_encoded),
                        "region": reg,
                        "type": "listing",
                        "query": group,
                    }
                )
    return sources


def filter_sources_by_name(sources: List[Dict[str, Any]], selected_sources: List[str] | None) -> List[Dict[str, Any]]:
    if not selected_sources:
        return sources
    selected = {normalize_source_name(s) for s in selected_sources if s}
    return [s for s in sources if s.get("name") in selected]


def get_region_defaults(region: str) -> List[str]:
    region_key = normalize_region(region) or "global"
    defaults = REGION_SITE_PRESETS.get(region_key, REGION_SITE_PRESETS.get("global", []))
    return defaults[:]


def filter_sources_by_region(sources: List[Dict[str, Any]], region: str) -> List[Dict[str, Any]]:
    region_key = normalize_region(region)
    if not region_key:
        return sources
    return [s for s in sources if s.get("region") in {region_key, "global"}]
