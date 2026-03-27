# Quick Start Guide - Best Practices Edition

## 🚀 Run Tests (New Features)

### By Priority
```bash
pytest -m P0                    # Critical tests only
pytest -m "P0 or P1"           # Critical + High priority
pytest -m "not P3"             # Skip low priority
```

### By Type
```bash
pytest -m smoke                # Quick smoke tests
pytest -m regression           # Full regression suite
pytest -m positive             # Happy path only
pytest -m negative             # Error scenarios
pytest -m edge_case            # Edge cases
```

### By Environment
```bash
# Development (fast & cheap)
python main.py --config config.dev.yaml --spec specs/petstore.yaml

# Staging (comprehensive)
python main.py --config config.staging.yaml --spec specs/petstore.yaml

# Production (critical only)
python main.py --config config.prod.yaml --spec specs/petstore.yaml
```

### With Coverage
```bash
pytest --cov=agents --cov=utils --cov-report=html
# Open reports/coverage/index.html in browser
```

### Parallel Execution
```bash
pytest -n 4                    # Run with 4 workers
pytest -n auto                 # Auto-detect CPU count
```

## 📊 View Reports

```bash
# HTML Report (human-readable)
open reports/pytest_report.html

# JUnit XML (for CI/CD)
cat reports/junit.xml

# CSV Report (for analysis)
open reports/test_results.csv

# Coverage Report
open reports/coverage/index.html
```

## 🎯 Test Case IDs

All tests now have IDs:
- Test Cases: `TC001`, `TC002`, `TC003`, ...
- Scenarios: `TC001_S01`, `TC001_S02`, ...

Use IDs for traceability:
```bash
# Find specific test
pytest -k TC001

# Run specific scenario
pytest tests/test_create_pet.py::test_TC001_S01
```

## 🔍 Debugging with Correlation IDs

Every test run gets a unique correlation ID for tracing:

```python
# In logs:
2024-01-17 10:30:00 [INFO] [REQ_20240117_abc123] Starting test execution
2024-01-17 10:30:01 [INFO] [REQ_20240117_abc123] API Request: POST /pets
2024-01-17 10:30:02 [INFO] [REQ_20240117_abc123] API Response: 201
```

Grep logs by correlation ID:
```bash
grep "REQ_20240117_abc123" logs/testagent.log
```

## ⚙️ Configuration Files

| File | Purpose | When to Use |
|------|---------|-------------|
| `config.dev.yaml` | Development | Local testing, debugging |
| `config.staging.yaml` | Staging | Pre-production validation |
| `config.prod.yaml` | Production | Production monitoring |
| `pytest.ini` | pytest config | Test execution settings |

## 📦 Install Dependencies

```bash
pip install -r requirements.txt
```

New packages added:
- `pytest-cov` - Coverage reporting
- `pytest-timeout` - Test timeouts
- `pytest-xdist` - Parallel execution
- `pytest-json-report` - JSON reports

## 🏆 Best Practices Checklist

✅ All tests have unique IDs (TC001, TC001_S01)  
✅ All tests have priorities (P0/P1/P2/P3)  
✅ All tests have markers (@smoke, @regression, @positive, @negative)  
✅ Correlation IDs for debugging  
✅ Retry logic for transient failures  
✅ Circuit breaker for cascading failures  
✅ JUnit XML for CI/CD  
✅ CSV reports for analysis  
✅ Environment-specific configs  
✅ Structured logging  

## 🔗 See Also

- [BEST_PRACTICES_IMPLEMENTED.md](BEST_PRACTICES_IMPLEMENTED.md) - Detailed implementation guide
- [ANALYSIS_COMPARISON.md](ANALYSIS_COMPARISON.md) - Comparison with testauto_genai
- [PROMPTS_GUIDE.md](PROMPTS_GUIDE.md) - AI prompt customization
- [README.md](README.md) - Full documentation
