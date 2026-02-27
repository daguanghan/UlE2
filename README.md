# UltraEvolve

A continuous evolution workspace and multi-agent platform for the AI era.

## Features

- **L-Search** - Literature Discovery & Extraction Agent
- **P-Search** - Patent Analysis & Validation Agent  
- **TechPath** - Technology Roadmap Planning Agent
- **AJob** - Global Academic Job Search Agent
- **Super-Agent Intelligence** - Multi-agent orchestration hub

## Quick Start

### 1. Environment Setup

```bash
# Clone the repository
git clone <your-repo-url>
cd UltraEvolveWeb-final

# Create Python virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configuration

```bash
# Copy environment template
cp .env.example .env

# Edit .env with your configuration
nano .env  # or use your preferred editor
```

Required environment variables:
- `DATABASE_URL` - PostgreSQL connection string
- `SUPABASE_URL` & `SUPABASE_ANON_KEY` - For authentication
- `ADMIN_ACCESS_TOKEN` - For admin operations
- `OPENAI_API_KEY` - For LLM features (optional)

### 3. Run the Application

```bash
# Start the server
./start.sh
# Select option 4 to start web version

# Or start directly with uvicorn
uvicorn app.main:app --reload --port 8000 --host 0.0.0.0
```

The application will be available at `http://localhost:8000`

## Project Structure

```
UltraEvolveWeb-final/
├── app/                      # Main application
│   ├── main.py              # FastAPI entry point
│   ├── config.py            # Configuration
│   ├── static/              # Frontend HTML/CSS/JS
│   │   ├── index.html       # Homepage
│   │   ├── jobs.html        # Job search
│   │   ├── literature.html  # Literature search
│   │   ├── patents.html     # Patent analysis
│   │   ├── roadmap.html     # Roadmap planning
│   │   ├── agents.html      # AI Agent hub
│   │   ├── login.html       # Sign in
│   │   ├── register.html    # Sign up
│   │   └── ...
│   ├── routers/             # API routes
│   ├── services/            # Business logic
│   ├── agents/              # Multi-agent system
│   └── utils/               # Utilities
├── docs/                    # Documentation
├── scripts/                 # Helper scripts
├── tests/                   # Test files
├── results/                 # Output directory
├── requirements.txt         # Python dependencies
├── start.sh                 # Startup script
├── Dockerfile              # Container config
└── README.md               # This file
```

## API Endpoints

- `GET /` - Web interface
- `GET /api/health` - Health check
- `GET /api/sites` - List configured job sites
- `POST /api/crawl` - Start crawling job
- `GET /api/job/{job_id}` - Check job status
- `GET /v1/jobs/search` - Search academic jobs
- `GET /v1/literature/search` - Search literature
- `POST /v1/agents/query` - Agent orchestration

## Deployment

### Docker

```bash
docker build -t ultraevolve .
docker run -p 8000:8000 --env-file .env ultraevolve
```

### Fly.io

```bash
fly deploy
```

## Development

```bash
# Run with auto-reload
uvicorn app.main:app --reload --port 8000

# Run tests
pytest tests/
```

## License

Apache 2.0

## Support

For issues and feature requests, please use GitHub Issues.
