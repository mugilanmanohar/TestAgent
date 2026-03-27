# Testing the Test Automation Agent System

This guide shows you how to test and verify the Test Automation Agent system.

## Prerequisites

1. Python 3.8+ installed
2. OpenAI API key with GPT-4 access
3. All dependencies installed: `pip install -r requirements.txt`

## Setup

1. **Create and configure .env file:**
```powershell
# Copy the example
cp .env.example .env

# Edit .env and add:
OPENAI_API_KEY=sk-your-actual-openai-api-key-here
OPENAI_MODEL=gpt-4-turbo-preview
BASE_URL=https://api.example.com
```

2. **Verify installation:**
```powershell
python -c "import openai, pydantic, yaml, requests, networkx; print('All dependencies installed!')"
```

## Test Scenarios

### Scenario 1: Basic Workflow (Recommended First Test)

**Test the complete workflow with the sample Pet Store API:**

```powershell
python main.py --spec specs/petstore-openapi.yaml --verbose
```

**Expected Output:**
```
✓ Loaded specification: Pet Store API
  Found 10 endpoints

✓ Analyzed dependencies: 5 relationships found
  Execution order determined for 10 endpoints

✓ Validation complete: 10 passed, 0 failed

✓ Created 10 test cases with 30 scenarios

✓ Test case review: approved

✓ Generated 10 test scripts

✓ Test script review: approved

Test Execution Summary
┌──────────────┬────────┐
│ Total Tests  │     30 │
│ Passed       │     xx │
│ Success Rate │  xx.x% │
└──────────────┴────────┘
```

**Check Generated Files:**
```powershell
# Feature files
ls features/

# Test scripts
ls tests/

# Reports
ls reports/
```

### Scenario 2: Stage-by-Stage Testing

**Test each stage individually:**

```powershell
# 1. Test parsing
python main.py --spec specs/petstore-openapi.yaml --stage parse
# Should parse without errors

# 2. Test dependency analysis
python main.py --spec specs/petstore-openapi.yaml --stage dependencies
# Should show dependency graph

# 3. Test validation only
python main.py --spec specs/petstore-openapi.yaml --stage validation
# Should validate all endpoints

# 4. Test test case generation
python main.py --spec specs/petstore-openapi.yaml --stage test_cases
# Should create .feature files in features/

# 5. Test script generation
python main.py --spec specs/petstore-openapi.yaml --stage generate_scripts
# Should create test_*.py files in tests/
```

### Scenario 3: Test with Your Own API

**Create your own OpenAPI spec:**

1. Create `specs/my-api.yaml` with your API definition
2. Run:
```powershell
python main.py --spec specs/my-api.yaml --verbose
```

### Scenario 4: Test with Live API

**If you have a running API:**

```powershell
python main.py \
  --spec specs/petstore-openapi.yaml \
  --base-url https://your-api.com \
  --swagger-url https://your-api.com/swagger.json \
  --verbose
```

## Verification Checklist

### ✅ Files Created

After running, verify these files exist:

```powershell
# Feature files (Cucumber)
ls features/*.feature

# Should see files like:
# - create_a_new_owner.feature
# - create_a_new_pet.feature
# - etc.

# Test scripts (pytest)
ls tests/test_*.py

# Should see files like:
# - test_create_a_new_owner.py
# - test_create_a_new_pet.py
# - conftest.py

# Reports
ls reports/*

# Should see:
# - report_YYYYMMDD_HHMMSS.html
# - report_YYYYMMDD_HHMMSS.json
# - report_YYYYMMDD_HHMMSS.md
```

### ✅ Feature File Quality

**Open a feature file and check:**

```gherkin
@owners @post
Feature: Create a new owner

  Background:
    Given I am authenticated with valid credentials

  @positive @smoke
  Scenario: Successfully create owner
    Given I have valid data for a new owner
    When I create a new owner
    Then the response status code should be 201
    And the response should contain the created resource ID

  @negative @validation
  Scenario: Attempt to create with invalid payload
    Given I have an invalid request payload
    When I send a POST request to "/owners"
    Then the response status code should be 400 or 422
    And the response should contain validation errors
```

**Verify:**
- [ ] Feature has clear description
- [ ] Scenarios include @positive, @negative, @edge_case tags
- [ ] Given-When-Then structure is correct
- [ ] Steps are clear and specific

### ✅ Test Script Quality

**Open a test script and check:**

```python
import pytest
from pytest_bdd import scenarios, given, when, then

# Feature file reference
scenarios('features/create_a_new_owner.feature')

@given("I have valid data for a new owner")
def step_valid_data(context):
    context["request_data"] = {
        "name": "Test Owner",
        "email": "test@example.com"
    }

@when("I create a new owner")
def step_create_owner(context, api_client, base_url):
    context["response"] = api_client.post(
        f"{base_url}/owners",
        json=context["request_data"]
    )
```

**Verify:**
- [ ] Imports are present
- [ ] Scenarios are loaded
- [ ] Step definitions exist
- [ ] Code is syntactically correct
- [ ] No TODO comments (or acceptable number)

### ✅ Dependency Order

**Check that dependencies are correct:**

```powershell
# Run with verbose to see dependency graph
python main.py --spec specs/petstore-openapi.yaml --stage dependencies --verbose
```

**Expected for Pet Store:**
```
Level 0:
  - POST /owners
  - GET /owners

Level 1:
  - GET /owners/{ownerId}
  - PUT /owners/{ownerId}
  - POST /pets

Level 2:
  - GET /pets/{petId}
  - PUT /pets/{petId}
  - DELETE /pets/{petId}
```

**Verify:**
- [ ] POST /owners is at Level 0 (no dependencies)
- [ ] POST /pets is at Level 1 (depends on owners)
- [ ] Pet operations with {petId} are at Level 2

## Running Generated Tests

### Option 1: Run All Tests

```powershell
cd tests
pytest -v
```

### Option 2: Run Specific Test

```powershell
cd tests
pytest test_create_a_new_owner.py -v
```

### Option 3: Run by Tag

```powershell
cd tests
pytest -m positive -v     # Run only positive tests
pytest -m negative -v     # Run only negative tests
```

## Troubleshooting

### Issue: "OpenAI API key not provided"

**Solution:**
```powershell
# Check .env file exists
cat .env

# Should contain:
OPENAI_API_KEY=sk-...

# If not, create it:
echo "OPENAI_API_KEY=your-key-here" > .env
```

### Issue: "No module named 'openai'"

**Solution:**
```powershell
pip install -r requirements.txt
```

### Issue: "Feature file not found"

**Solution:**
The test scripts reference feature files. Make sure to run the complete workflow first:
```powershell
python main.py --spec specs/petstore-openapi.yaml
```

### Issue: Tests fail to execute

**Check:**
1. pytest is installed: `pip install pytest pytest-bdd`
2. Feature files exist: `ls features/`
3. Test scripts are valid Python: `python -m py_compile tests/test_*.py`

### Issue: "Rate limit exceeded" from OpenAI

**Solution:**
- Wait a few moments and try again
- Reduce the number of endpoints in your spec
- Use a different model with higher limits

## Validation Tests

### Test 1: Verify Dependency Detection

**Expected:** System should detect that pets depend on owners

```powershell
python main.py --spec specs/petstore-openapi.yaml --stage dependencies
```

Look for output showing POST /pets depends on POST /owners.

### Test 2: Verify Test Coverage

**Expected:** Each endpoint should have positive, negative, and edge case tests

```powershell
python main.py --spec specs/petstore-openapi.yaml --stage test_cases
cat features/create_a_new_owner.feature
```

Count scenarios - should have at least 3 per endpoint.

### Test 3: Verify Script Generation

**Expected:** Valid Python code with pytest-bdd decorators

```powershell
python main.py --spec specs/petstore-openapi.yaml --stage generate_scripts
python -m py_compile tests/test_*.py
```

Should compile without syntax errors.

## Performance Benchmarks

**Typical execution times (varies by API complexity):**

| Stage                  | Time (10 endpoints) |
|------------------------|---------------------|
| Parsing                | < 1 second          |
| Dependency Analysis    | < 1 second          |
| Validation             | 2-5 seconds         |
| Test Case Creation     | 10-30 seconds       |
| Test Case Review       | 5-10 seconds        |
| Script Generation      | 10-20 seconds       |
| Script Review          | 5-10 seconds        |
| Test Execution         | 5-30 seconds        |
| **Total**              | **40-100 seconds**  |

## Success Criteria

Your test is successful if:

- [x] All stages complete without errors
- [x] Feature files are generated with proper Gherkin syntax
- [x] Test scripts are generated with valid Python code
- [x] Dependency order is logically correct
- [x] Reports are generated in HTML, JSON, and Markdown
- [x] Generated tests can be executed with pytest
- [x] No critical issues in review feedback

## Next Steps

Once basic testing passes:

1. **Test with your own APIs**: Use real OpenAPI specs
2. **Customize configuration**: Edit `config.yaml` to adjust behavior
3. **Extend agents**: Add custom agents for specific needs
4. **Integrate CI/CD**: Add to your deployment pipeline
5. **Run regularly**: Schedule automated test generation

## Getting Help

If you encounter issues:

1. Check the logs (use `--verbose` flag)
2. Review QUICKSTART.md for setup instructions
3. Check ARCHITECTURE.md for system design
4. Review the error messages carefully
5. Verify all prerequisites are installed

Happy Testing! 🚀
