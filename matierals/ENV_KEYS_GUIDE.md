# Environment Keys Guide (Local)

This project reads keys directly from environment variables. The provided
start.sh can load a local .env file automatically, or you can export variables
in your shell before starting the server.

Required for full functionality:

- TAVILY_API_KEY
  - Used by the search aggregator for literature/patent/roadmap pipelines.
  - If missing, search returns empty results and pipelines downgrade.
  - Get it from the Tavily dashboard (official site).

- LITELLM_API_KEY
  - Used by LiteLLM to call the chosen LLM model (default: gpt-4.1-mini).
  - If missing, summarization/analysis is disabled and responses degrade.
  - This should be the provider key (OpenAI/Anthropic/etc.) that matches
    LITELLM_MODEL.
  - If you use OpenAI, set LITELLM_API_KEY to your OpenAI key. You can also
    export OPENAI_API_KEY for provider registry metadata.

Optional:

- DATABASE_URL
  - Enables Postgres-backed job storage; otherwise in-memory store is used.
  - Example:
    postgresql://user:password@host:5432/dbname

- JOBS_RSS_SOURCES_JSON
  - Overrides default RSS sources for jobs.
  - Example (single line JSON):
    [{"name":"euraxess","url":"https://euraxess.ec.europa.eu/jobs/search?format=rss","region":"eu","org":"","location":""}]

- JOBS_LISTING_SOURCES_JSON
  - Overrides default HTML listing sources for jobs (non-RSS).
  - Example (single line JSON):
    [{"name":"jobs.ac.uk","url":"https://www.jobs.ac.uk/search/?keywords=professor&locations=UK","region":"uk"}]

- CRAWL4_AI_BASE_DIRECTORY
  - Overrides Crawl4AI cache home directory.
  - Recommended in restricted environments to keep cache under the repo.
  - Example:
    /path/to/your/project

- SEMANTIC_SCHOLAR_API_KEY
  - Optional Semantic Scholar API key for higher rate limits.
  - If missing, requests still work with stricter limits.

- PATENTSVIEW_API_KEY
  - Optional PatentsView API key (if your plan requires one).
  - If missing, the public API is used.

- PATENTSVIEW_BASE_URL
  - Overrides PatentsView API endpoint.
  - Example:
    https://api.patentsview.org/patents/query

- EPO_OPS_KEY / EPO_OPS_SECRET
  - EPO OPS API credentials (required if enabling EPO OPS source).

- USPTO_PEDS_BASE_URL
  - Overrides USPTO PEDS API endpoint.
  - Example:
    https://ped.uspto.gov/api/queries

- FEATURE_LITERATURE_OPENALEX
  - Toggle OpenAlex literature source (default: true).

- FEATURE_LITERATURE_SEMANTIC_SCHOLAR
  - Toggle Semantic Scholar literature source (default: true).

- FEATURE_PATENTS_PATENTSVIEW
  - Toggle PatentsView patent source (default: true).

- FEATURE_PATENTS_EPO_OPS
  - Toggle EPO OPS patent source (default: false, requires credentials).

- FEATURE_PATENTS_USPTO
  - Toggle USPTO PEDS patent source (default: false).

- FEATURE_ROADMAP_LANGGRAPH
  - Toggle LangGraph orchestration for roadmap pipeline (default: true).

How to set variables in the current shell:

  export TAVILY_API_KEY="your_key_here"
  export LITELLM_API_KEY="your_key_here"
  export LITELLM_MODEL="gpt-4.1-mini"
  export OPENAI_API_KEY="your_key_here"
  export DATABASE_URL="postgresql://user:password@host:5432/dbname"
  export JOBS_RSS_SOURCES_JSON='[{"name":"example","url":"https://example.com/rss","region":"global"}]'
  export CRAWL4_AI_BASE_DIRECTORY="/path/to/your/project"
  export SEMANTIC_SCHOLAR_API_KEY="your_key_here"
  export PATENTSVIEW_API_KEY="your_key_here"
  export PATENTSVIEW_BASE_URL="https://api.patentsview.org/patents/query"
  export EPO_OPS_KEY="your_key_here"
  export EPO_OPS_SECRET="your_key_here"
  export USPTO_PEDS_BASE_URL="https://ped.uspto.gov/api/queries"
  export FEATURE_LITERATURE_OPENALEX="true"
  export FEATURE_LITERATURE_SEMANTIC_SCHOLAR="true"
  export FEATURE_PATENTS_PATENTSVIEW="true"
  export FEATURE_PATENTS_EPO_OPS="false"
  export FEATURE_PATENTS_USPTO="false"
  export FEATURE_ROADMAP_LANGGRAPH="true"
![1766661397621](image/ENV_KEYS_GUIDE/1766661397621.png)![1766661402210](image/ENV_KEYS_GUIDE/1766661402210.png)![1766661410617](image/ENV_KEYS_GUIDE/1766661410617.png)![1766661411258](image/ENV_KEYS_GUIDE/1766661411258.png)![1766661414586](image/ENV_KEYS_GUIDE/1766661414586.png)![1766661419641](image/ENV_KEYS_GUIDE/1766661419641.png)
Start the server after exporting (or use .env with start.sh):

  .venv/bin/uvicorn app.main:app --port 8000

The provided start.sh loads .env automatically if it exists.

If you want to use a .env file manually:

  set -a
  source .env
  set +a
