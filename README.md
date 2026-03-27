# Test Automation Agent System

A sophisticated multi-agent system for automated API test generation, validation, and execution based on OpenAPI specifications.

## Overview

This system uses a hierarchical agent architecture to automatically:
1. Validate OpenAPI specs against Swagger API endpoints
2. Generate comprehensive Cucumber test cases
3. Review test cases for quality and coverage
4. Generate executable test scripts
5. Review test scripts for correctness
6. Execute tests in dependency-aware order
7. Generate comprehensive test reports

## Architecture

### Agent Hierarchy

```
Root Agent (Orchestrator)
├── Validation Agent
├── Test Case Creation Agent
├── Test Case Reviewer Agent
├── Test Script Generation Agent
├── Test Script Reviewer Agent
└── Test Execution & Report Generation Agent
```

### Key Features

- **Contract Validation**: Validates all endpoints, paths, payloads, and error codes
- **Dependency Resolution**: Automatically determines test execution order (e.g., parent entities before child entities)
- **Comprehensive Coverage**: Generates positive, negative, and edge case scenarios
- **Multi-stage Review**: Both test cases and scripts are reviewed before execution
- **Rich Reporting**: Allure, HTML, and JSON report formats

## Setup

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Create your `.env` file
```bash
cp .env.example .env
```

Open `.env` and fill in **only the secrets** listed below. Everything else (URLs, timeouts, model settings) is already configured in the YAML config files.

#### Required secrets — must be set in `.env`

| Variable | Description | Where to get it |
|---|---|---|
| `OPENAI_API_KEY` | OpenAI API key for AI agents | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) |
| `API_TOKEN` | Bearer token to authenticate against the API under test | Your API's auth endpoint or team lead |
| `ADMIN_TOKEN` | Admin-level token (used for setup/teardown of test data) | Your API's admin credentials |

> ⚠️ **Never put tokens or API keys in any YAML config file or commit them to git.**  
> `.env` is listed in `.gitignore` — it is local to your machine only.

#### Your `.env` should look like this
```bash
OPENAI_API_KEY=sk-proj-your-real-key-here
API_TOKEN=your-api-bearer-token
ADMIN_TOKEN=your-admin-bearer-token
```

Leave all other lines in `.env` as-is — they are optional overrides and have defaults in the YAML configs.

---

### 3. Select the right config file for your environment

URLs, timeouts, model settings, and agent behaviour are all configured per-environment in the `configs/` folder — **no need to touch `.env` for these**.

| Environment | Config file | `api.base_url` |
|---|---|---|
| Local dev | `configs/config.dev.yaml` | `http://localhost:8080` |
| Staging | `configs/config.staging.yaml` | `https://staging-api.example.com` |
| Production | `configs/config.prod.yaml` | `https://api.example.com` |

Pass the config with `--config` (default is `./config.yaml`):
```bash
# Local dev (default)
python main.py --spec specs/openapi.yaml --config configs/config.dev.yaml

# Staging
python main.py --spec specs/openapi.yaml --config configs/config.staging.yaml
```

---

### 4. Place your OpenAPI spec in the `specs/` directory

The spec path is set in the YAML config (`api.spec_path`) or passed via `--spec`.

---

### CI/CD Setup

In a CI/CD pipeline (GitHub Actions, Azure DevOps, GitLab CI), **you do not need a `.env` file**.  
Set secrets as pipeline variables instead:

```yaml
# GitHub Actions example
env:
  OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
  API_TOKEN:      ${{ secrets.API_TOKEN }}
  ADMIN_TOKEN:    ${{ secrets.ADMIN_TOKEN }}
```

Then pass the appropriate config file for the pipeline stage:
```bash
python main.py --spec specs/openapi.yaml --config configs/config.staging.yaml
```

See the **CI/CD Pipeline Stages** section below for the full multi-stage pipeline setup.

## Usage

### Basic Usage

```bash
python main.py --spec specs/openapi.yaml --swagger-url https://api.example.com/swagger.json
```

### Advanced Options

```bash
# Run with custom config
python main.py --config custom_config.yaml --spec specs/openapi.yaml

# Run only validation
python main.py --spec specs/openapi.yaml --stage validation

# Run with verbose logging
python main.py --spec specs/openapi.yaml --verbose
```

## Project Structure

```
TestAgent/
├── agents/                 # Agent implementations
│   ├── root_agent.py
│   ├── validation_agent.py
│   ├── test_case_creation_agent.py
│   ├── test_case_reviewer_agent.py
│   ├── test_script_generation_agent.py
│   ├── test_script_reviewer_agent.py
│   └── test_execution_agent.py
├── utils/                  # Utility modules
│   ├── dependency_resolver.py
│   ├── openapi_parser.py
│   ├── api_client.py
│   └── report_generator.py
├── models/                 # Data models
│   ├── spec_models.py
│   ├── test_case_models.py
│   └── result_models.py
├── features/              # Generated Cucumber features
├── tests/                 # Generated test scripts
├── reports/               # Test execution reports
├── specs/                 # OpenAPI specifications
├── config.yaml           # Agent configuration
├── requirements.txt      # Python dependencies
└── main.py              # Entry point
```

## Dependency Resolution

The system automatically analyzes API relationships to determine execution order:

**Example**: 
- To create a `Pet` entity, a `Owner` entity must exist
- The system will:
  1. Detect this dependency from the OpenAPI spec
  2. Generate tests for `Owner` creation first
  3. Generate tests for `Pet` creation that reference created owners
  4. Execute tests in the correct order

## CI/CD Pipeline Stages

Not all tests should run at every pipeline stage. Here is the recommended strategy:

```
Every PR / commit push
        ↓  fast feedback (~30s, no live API needed)
        pytest -m "not integration"

Merged to main
        ↓  deeper check against staging (~5 min)
        pytest -m "integration and (smoke or P0)"

Before production release
        ↓  minimal safe smoke test against prod
        pytest -m "smoke and prod"
```

### Why this split?

| Marker | Meaning | When it runs |
|---|---|---|
| `not integration` | Unit + contract tests, no live API | Every PR |
| `integration` | Tests that call a real API endpoint | Post-merge to main |
| `smoke` | Fastest critical-path tests only | Every stage |
| `P0` | Must-pass tests — release blocked if these fail | Post-merge + release |
| `prod` | Tests safe to run against production | Release gate only |

> Running `not integration` on every PR gives fast feedback without needing a live API.  
> Running `integration` post-merge ensures code is validated against a real environment before release.  
> **Local dev runs everything** — that's your earliest feedback loop.

---

### GitHub Actions example (`.github/workflows/test.yml`)

```yaml
name: Test Automation Pipeline

on:
  pull_request:
  push:
    branches: [main]

env:
  OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
  API_TOKEN:      ${{ secrets.API_TOKEN }}
  ADMIN_TOKEN:    ${{ secrets.ADMIN_TOKEN }}

jobs:
  # ── Stage 1: Every PR — fast, no live API ─────────────────────────────────
  unit-and-contract:
    name: Unit & Contract Tests (no live API)
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r requirements.txt
      - name: Generate tests from spec
        run: python main.py --spec specs/petstore-openapi.yaml --config configs/config.dev.yaml --stage generate_scripts
      - name: Run non-integration tests
        run: pytest -m "not integration" --config configs/config.dev.yaml

  # ── Stage 2: Post-merge to main — integration against staging ─────────────
  integration-staging:
    name: Integration Tests (staging)
    runs-on: ubuntu-latest
    needs: unit-and-contract
    if: github.ref == 'refs/heads/main'
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r requirements.txt
      - name: Generate tests from spec
        run: python main.py --spec specs/petstore-openapi.yaml --config configs/config.staging.yaml --stage generate_scripts
      - name: Run smoke + P0 integration tests
        run: pytest -m "integration and (smoke or P0)" --config configs/config.staging.yaml
        env:
          API_TOKEN: ${{ secrets.STAGING_API_TOKEN }}

  # ── Stage 3: Release gate — smoke test against production ─────────────────
  smoke-prod:
    name: Production Smoke Test
    runs-on: ubuntu-latest
    needs: integration-staging
    if: startsWith(github.ref, 'refs/tags/')
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r requirements.txt
      - name: Run production smoke tests
        run: pytest -m "smoke and prod" --config configs/config.prod.yaml
        env:
          API_TOKEN: ${{ secrets.PROD_API_TOKEN }}
```

### Azure DevOps example (`azure-pipelines.yml`)

```yaml
trigger:
  branches:
    include: [main]

variables:
  OPENAI_API_KEY: $(OPENAI_API_KEY)
  API_TOKEN:      $(API_TOKEN)

stages:
  - stage: UnitContract
    displayName: Unit & Contract Tests
    jobs:
      - job: Test
        steps:
          - script: pip install -r requirements.txt
          - script: python main.py --spec specs/petstore-openapi.yaml --config configs/config.dev.yaml --stage generate_scripts
          - script: pytest -m "not integration"

  - stage: IntegrationStaging
    displayName: Integration Tests (Staging)
    dependsOn: UnitContract
    condition: and(succeeded(), eq(variables['Build.SourceBranch'], 'refs/heads/main'))
    jobs:
      - job: Test
        steps:
          - script: pip install -r requirements.txt
          - script: python main.py --spec specs/petstore-openapi.yaml --config configs/config.staging.yaml --stage generate_scripts
          - script: pytest -m "integration and (smoke or P0)" --config configs/config.staging.yaml

  - stage: ProdSmoke
    displayName: Production Smoke Test
    dependsOn: IntegrationStaging
    condition: and(succeeded(), startsWith(variables['Build.SourceBranch'], 'refs/tags/'))
    jobs:
      - job: Test
        steps:
          - script: pip install -r requirements.txt
          - script: pytest -m "smoke and prod" --config configs/config.prod.yaml
```

---

## License

MIT


Run :
$env:PYTHONUTF8="1" ; $env:PYTHONIOENCODING="utf-8" ; .\.venv\Scripts\python.exe main.py --spec specs/parent-pet-api.yaml