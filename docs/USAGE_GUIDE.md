# UltraEvolve - Usage Guide

## Web Interface

Open `http://localhost:8000` in your browser.

### Main Features

1. **L-Search** - Literature Discovery
   - Search academic papers from multiple databases
   - Export to Markdown, Word, PDF, BibTeX
   - AI-powered synthesis with citations

2. **P-Search** - Patent Analysis
   - Search patents from USPTO, EPO, WIPO
   - Similarity analysis and claim summarization
   - Risk assessment reports

3. **TechPath** - Technology Roadmap
   - Generate technology roadmaps from concepts
   - Phased planning with milestones
   - Reference-based recommendations

4. **AJob** - Academic Job Search
   - Search faculty positions globally
   - UK, EU, US, Australia/NZ, Germany
   - CV parsing and keyword extraction
   - Export to CSV and calendar

5. **Super-Agent Intelligence**
   - Multi-agent orchestration hub
   - Parallel tool execution
   - Trust management system

## API Usage

### Search Jobs

```bash
curl "http://localhost:8000/v1/jobs/search?keywords=machine+learning&region=us"
```

### Search Literature

```bash
curl "http://localhost:8000/v1/literature/search?q=transformer+architecture&size=10"
```

### Agent Query

```bash
curl -X POST "http://localhost:8000/v1/agents/query" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{"query": "Find AI chip papers and jobs"}'
```

## Authentication

1. Request invite code at `/static/invite_apply.html`
2. Register at `/static/register.html`
3. Sign in at `/static/login.html`

## Export Formats

- **Literature**: Markdown, Word, PDF, BibTeX, RIS, JSONL
- **Jobs**: CSV, ICS (calendar), JSONL
- **Patents**: PDF reports
- **Roadmaps**: Markdown
