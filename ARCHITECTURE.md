# Test Automation Agent System - Architecture

## System Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Root Orchestrator Agent                       │
│                    (Manages workflow & sub-agents)                   │
└────────────┬────────────────────────────────────────────────────────┘
             │
             ├─► Stage 1: OpenAPI Parsing
             │   └─► OpenAPIParser → Parses YAML/JSON specs
             │
             ├─► Stage 2: Dependency Analysis
             │   └─► DependencyResolver → Builds dependency graph
             │       └─► NetworkX → Topological sort for execution order
             │
             ├─► Stage 3: Validation
             │   ┌────────────────────────────────────────┐
             │   │      Validation Agent (GPT-4)          │
             │   ├────────────────────────────────────────┤
             │   │ • Validate paths vs Swagger            │
             │   │ • Validate request/response schemas    │
             │   │ • Validate error codes                 │
             │   │ • Check endpoint accessibility         │
             │   └────────────────────────────────────────┘
             │
             ├─► Stage 4: Test Case Creation
             │   ┌────────────────────────────────────────┐
             │   │   Test Case Creation Agent (GPT-4)     │
             │   ├────────────────────────────────────────┤
             │   │ • Generate Cucumber scenarios          │
             │   │ • Create positive test cases           │
             │   │ • Create negative test cases           │
             │   │ • Create edge case scenarios           │
             │   │ • Output: .feature files               │
             │   └────────────────────────────────────────┘
             │
             ├─► Stage 5: Test Case Review
             │   ┌────────────────────────────────────────┐
             │   │   Test Case Reviewer Agent (GPT-4)     │
             │   ├────────────────────────────────────────┤
             │   │ • Analyze test coverage                │
             │   │ • Check scenario diversity             │
             │   │ • Identify gaps                        │
             │   │ • Suggest improvements                 │
             │   └────────────────────────────────────────┘
             │
             ├─► Stage 6: Test Script Generation
             │   ┌────────────────────────────────────────┐
             │   │ Test Script Generation Agent (GPT-4)   │
             │   ├────────────────────────────────────────┤
             │   │ • Generate pytest-bdd scripts          │
             │   │ • Create step definitions              │
             │   │ • Generate fixtures & helpers          │
             │   │ • Output: test_*.py files              │
             │   └────────────────────────────────────────┘
             │
             ├─► Stage 7: Test Script Review
             │   ┌────────────────────────────────────────┐
             │   │  Test Script Reviewer Agent (GPT-4)    │
             │   ├────────────────────────────────────────┤
             │   │ • Validate Python syntax               │
             │   │ • Check API calls match spec           │
             │   │ • Review code quality                  │
             │   │ • Identify hardcoded values            │
             │   └────────────────────────────────────────┘
             │
             └─► Stage 8: Test Execution & Reporting
                 ┌────────────────────────────────────────┐
                 │ Test Execution Agent                   │
                 ├────────────────────────────────────────┤
                 │ • Execute tests in dependency order    │
                 │ • Collect results                      │
                 │ • Generate HTML/JSON/MD reports        │
                 │ • Calculate metrics                    │
                 └────────────────────────────────────────┘
```

## Data Flow

```
OpenAPI Spec (YAML/JSON)
        │
        ▼
┌───────────────┐
│ Parse & Model │ → APIEndpoint, OpenAPISpec
└───────┬───────┘
        │
        ▼
┌───────────────────┐
│ Dependency Graph  │ → EndpointDependency, Execution Order
└────────┬──────────┘
         │
         ▼
┌──────────────────┐
│ Validation       │ → ValidationResult
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Test Cases       │ → TestCase, TestScenario, TestStep
│ (Cucumber)       │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Review Feedback  │ → ReviewFeedback
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Test Scripts     │ → Python files (pytest-bdd)
│ (pytest-bdd)     │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Script Review    │ → ReviewFeedback
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Test Execution   │ → TestResult, ExecutionResult
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Reports          │ → HTML, JSON, Markdown
│ (HTML/JSON/MD)   │
└──────────────────┘
```

## Dependency Resolution Example

```
Pet Store API Dependencies:

Endpoints:
  POST /owners           (Level 0 - No dependencies)
  GET  /owners           (Level 0 - No dependencies)
  GET  /owners/{id}      (Level 1 - Depends on POST /owners)
  PUT  /owners/{id}      (Level 1 - Depends on POST /owners)
  DELETE /owners/{id}    (Level 1 - Depends on POST /owners)
  
  POST /pets             (Level 1 - Depends on POST /owners)
  GET  /pets             (Level 0 - No dependencies)
  GET  /pets/{id}        (Level 2 - Depends on POST /pets)
  PUT  /pets/{id}        (Level 2 - Depends on POST /pets)
  DELETE /pets/{id}      (Level 2 - Depends on POST /pets)

Dependency Graph:
  POST /owners ──┬──> GET  /owners/{id}
                 ├──> PUT  /owners/{id}
                 ├──> DELETE /owners/{id}
                 └──> POST /pets ──┬──> GET  /pets/{id}
                                   ├──> PUT  /pets/{id}
                                   └──> DELETE /pets/{id}

Execution Order (Topological Sort):
  1. POST /owners
  2. GET  /owners
  3. GET  /owners/{id}
  4. PUT  /owners/{id}
  5. POST /pets
  6. GET  /pets
  7. GET  /pets/{id}
  8. PUT  /pets/{id}
  9. DELETE /pets/{id}
  10. DELETE /owners/{id}
```

## Agent Communication Pattern

```
┌──────────────┐
│  Root Agent  │
└──────┬───────┘
       │
       │ 1. Execute Validation
       ├────────────────────────────┐
       │                            ▼
       │                   ┌─────────────────┐
       │                   │ Validation Agent│
       │                   └────────┬────────┘
       │                            │
       │ 2. Return ValidationResult │
       │◄───────────────────────────┘
       │
       │ 3. Execute Test Creation
       ├────────────────────────────┐
       │                            ▼
       │                   ┌──────────────────────┐
       │                   │ Test Creation Agent  │
       │                   └──────────┬───────────┘
       │                              │
       │ 4. Return TestSuite          │
       │◄─────────────────────────────┘
       │
       │ 5. Execute Review
       ├────────────────────────────┐
       │                            ▼
       │                   ┌──────────────────┐
       │                   │  Reviewer Agent  │
       │                   └────────┬─────────┘
       │                            │
       │ 6. Return ReviewFeedback   │
       │◄───────────────────────────┘
       │
       ... (continues for all agents)
```

## Test Case Generation Pattern

```
For Each Endpoint:
  ├─► Positive Scenarios (Priority 1)
  │   ├─ Happy path with valid data
  │   ├─ Successful authentication
  │   └─ Expected response codes
  │
  ├─► Negative Scenarios (Priority 2)
  │   ├─ Invalid authentication
  │   ├─ Invalid payload
  │   ├─ Resource not found
  │   ├─ Missing required fields
  │   └─ Unauthorized access
  │
  └─► Edge Cases (Priority 3)
      ├─ Empty string values
      ├─ Boundary values
      ├─ Special characters
      ├─ Maximum length inputs
      └─ Null/undefined values
```

## File Generation Flow

```
OpenAPI Spec
     │
     ▼
Test Case Creation Agent
     │
     ├─► Feature File 1
     │   ┌──────────────────────────────┐
     │   │ @owners @post                │
     │   │ Feature: Create owner        │
     │   │   Scenario: Success          │
     │   │     Given valid data         │
     │   │     When I create owner      │
     │   │     Then status is 201       │
     │   │   Scenario: Invalid data     │
     │   │     Given invalid data       │
     │   │     When I create owner      │
     │   │     Then status is 400       │
     │   └──────────────────────────────┘
     │
     └─► Feature File 2, 3, ...
           │
           ▼
Test Script Generation Agent
     │
     ├─► Test Script 1
     │   ┌──────────────────────────────┐
     │   │ import pytest                │
     │   │ from pytest_bdd import ...   │
     │   │                              │
     │   │ @given("valid data")         │
     │   │ def step_valid_data():       │
     │   │     ...                      │
     │   │                              │
     │   │ @when("I create owner")      │
     │   │ def step_create():           │
     │   │     ...                      │
     │   └──────────────────────────────┘
     │
     └─► Test Script 2, 3, ...
           │
           ▼
Test Execution Agent
     │
     └─► Reports
         ├─► HTML Report (Interactive)
         ├─► JSON Report (CI/CD)
         └─► Markdown Report (Readable)
```

---

## Prompt Architecture

All agent prompts and AI settings are centralised in `prompts/agent_prompts.yaml` — no prompts are hardcoded in Python files.

```
prompts/agent_prompts.yaml   ← define prompts, temperature, max_tokens per agent
        ↓
utils/prompt_loader.py       ← loads YAML, exposes get_system_prompt(), get_temperature() etc.
        ↓
agents/base_agent.py         ← auto-loads prompt for each agent via get_system_prompt()
        ↓
Specialized Agents           ← call generate_completion(), prompt is injected automatically
```

### Customising Agent Behaviour

Edit `prompts/agent_prompts.yaml` — no Python changes needed:

```yaml
# Change creativity level
test_case_creation_agent:
  temperature: 0.9   # Higher = more creative scenarios

# Add custom instructions
validation_agent:
  system_prompt: |
    You are an API Validation Expert.
    Always check for GDPR compliance in data fields.

# Use a cheaper model for a specific agent
test_execution_agent:
  model: "gpt-3.5-turbo"

# Disable AI for an agent entirely
features:
  enable_ai_validation: false
```

See `PROMPTS_GUIDE.md` for the full reference on writing and customising prompts.

---

## Test Data Generator

The **Test Data Generator Agent** (Stage 4 in the pipeline) automatically generates typed test data directly from OpenAPI component schemas — no manual factories or Faker required.

### What it generates per schema

| Type | Purpose | Example |
|---|---|---|
| `valid` | Happy-path data that passes all validations | `{id: "uuid", name: "John", email: "john@example.com"}` |
| `invalid` | Negative test data — missing/wrong fields | `{name: "John"}` ← missing required `id` |
| `edge_cases` | Boundary values | `{name: ""}` ← empty string, min/max values |

### Data flow

```
OpenAPI schemas (components)
        ↓
TestDataGeneratorAgent
        ↓
{ "Owner": { valid: [...], invalid: [...], edge_cases: [...] },
  "Pet":   { valid: [...], invalid: [...], edge_cases: [...] } }
        ↓
TestCaseCreationAgent   ← uses data inline in Cucumber scenarios
        ↓
TestScriptGenerationAgent ← writes test_data_fixtures.py
        ↓
Test Execution          ← pytest fixtures inject the data
```

### Key capabilities
- Respects types, formats (`email`, `uuid`, `date-time`), `required` fields, `min`/`max` constraints
- Detects foreign-key relationships (`ownerId → Owner`) and links generated IDs correctly
- Works entirely from the spec — no live API needed at data-generation time
