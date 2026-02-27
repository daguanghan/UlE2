# UltraEvolve - Installation Complete

## Environment Setup

```bash
# Create virtual environment
python3 -m venv .venv

# Activate
source .venv/bin/activate  # Linux/Mac
# or: .venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt
```

## Configuration

```bash
# Copy environment template
cp .env.example .env

# Edit with your configuration
nano .env
```

Required variables:
- `DATABASE_URL` - PostgreSQL connection string
- `SUPABASE_URL` & `SUPABASE_ANON_KEY` - For authentication
- `ADMIN_ACCESS_TOKEN` - For admin operations
- `OPENAI_API_KEY` - For LLM features (optional)

## Start the Application

```bash
# Using startup script
./start.sh

# Or directly with uvicorn
uvicorn app.main:app --reload --port 8000
```

Access the application at `http://localhost:8000`

## Project Structure

```
UltraEvolveWeb-final/
├── app/              # Main application
├── docs/             # Documentation
├── scripts/          # Helper scripts
├── tests/            # Tests
├── requirements.txt  # Dependencies
└── start.sh          # Startup script
```

## Verification

```bash
# Test API health
curl http://localhost:8000/api/health

# Expected: {"status":"ok","jobs":0}
```
