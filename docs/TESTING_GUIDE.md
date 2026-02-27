# UltraEvolve - Testing Guide

## Quick Tests

### 1. Health Check

```bash
curl http://localhost:8000/api/health
```

### 2. Test Job Search

```bash
curl "http://localhost:8000/v1/jobs/search?keywords=computer+science&region=uk&size=5"
```

### 3. Test Literature Search

```bash
curl "http://localhost:8000/v1/literature/search?q=machine+learning&size=5"
```

## End-to-End Testing

```bash
# Run integration tests
python tests/integration_test.py

# Run regression tests
python tests/regression_jobs.py
```

## Manual Testing Checklist

- [ ] Homepage loads correctly
- [ ] Navigation works
- [ ] Job search returns results
- [ ] Literature search returns results
- [ ] Export functions work
- [ ] Authentication flow works
- [ ] Admin panel accessible with token

## Performance Testing

```bash
# Using Apache Bench (ab)
ab -n 100 -c 10 http://localhost:8000/api/health

# Using curl with timing
curl -w "@curl-format.txt" -o /dev/null -s http://localhost:8000/api/health
```

## Troubleshooting

### Database Connection Issues

```bash
# Check PostgreSQL status
pg_isready -h localhost -p 5432
```

### Python Environment Issues

```bash
# Recreate virtual environment
rm -rf .venv
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Port Already in Use

```bash
# Find process using port 8000
lsof -i :8000

# Kill process
kill -9 <PID>
```
