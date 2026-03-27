# Agent Prompts & Role-Based Instructions Guide

## 📍 Where Are the Prompts?

All agent prompts and role-based instructions are centralized in:

```
TestAgent/
├── prompts/
│   └── agent_prompts.yaml      ← ALL PROMPTS HERE
├── utils/
│   └── prompt_loader.py        ← Loads prompts dynamically
└── agents/
    ├── base_agent.py           ← Uses prompts via get_system_prompt()
    ├── validation_agent.py     ← Original (hardcoded logic)
    └── validation_agent_enhanced.py ← Enhanced (uses AI prompts)
```

## 🎯 How It Works

### 1. **Define Prompts in YAML** (`prompts/agent_prompts.yaml`)

Each agent has its own configuration:

```yaml
validation_agent:
  system_prompt: |
    You are an API Validation Expert...
    Your responsibilities:
    1. Validate OpenAPI specs
    2. Compare against Swagger
    ...
  temperature: 0.3
  max_tokens: 2000
```

### 2. **Load Prompts Dynamically** (`utils/prompt_loader.py`)

```python
from utils.prompt_loader import get_prompt_loader

loader = get_prompt_loader()
prompt = loader.get_system_prompt('validation_agent')
temp = loader.get_temperature('validation_agent')
```

### 3. **Use in Agents** (`agents/base_agent.py`)

```python
class BaseAgent:
    def generate_completion(self, user_prompt: str):
        # Automatically loads system prompt from config
        system_prompt = self.get_system_prompt()
        
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
        )
```

## 🤖 Available Agents & Their Prompts

### 1. **Validation Agent** (`validation_agent`)

**Role**: API contract validation expert

**System Prompt** (from `agent_prompts.yaml`):
- Validates OpenAPI spec structure
- Compares spec vs Swagger API
- Checks endpoint paths, methods, parameters
- Verifies error code coverage

**Temperature**: `0.3` (precise validation)

**Example Usage**:
```python
agent = ValidationAgentEnhanced()
issues = agent._ai_validate_endpoint(endpoint, swagger_spec)
```

### 2. **Test Case Creation Agent** (`test_case_creation_agent`)

**Role**: Senior QA Engineer for Cucumber/Gherkin

**System Prompt**:
- Creates positive/negative/edge test scenarios
- Follows Gherkin syntax (Given-When-Then)
- Uses proper tags (@positive, @negative, @smoke)
- Respects dependency order

**Temperature**: `0.7` (creative test scenarios)

**Example Usage**:
```python
agent = TestCaseCreationAgent()
scenarios = agent._generate_scenarios_with_ai(endpoint)
```

### 3. **Test Case Reviewer Agent** (`test_case_reviewer_agent`)

**Role**: QA Test Architect

**System Prompt**:
- Reviews test coverage completeness
- Analyzes positive/negative/edge case balance
- Identifies missing scenarios
- Suggests improvements

**Temperature**: `0.7`

**Current Implementation**:
```python
# Already uses AI prompts!
response = self.generate_completion(
    system_prompt=system_prompt,
    user_prompt=user_prompt
)
```

### 4. **Test Script Generation Agent** (`test_script_generation_agent`)

**Role**: Python Test Automation Engineer

**System Prompt**:
- Converts Gherkin → pytest-bdd
- Generates fixtures and step definitions
- Implements API calls with proper assertions
- Follows pytest best practices

**Temperature**: `0.5` (precise code generation)

### 5. **Test Script Reviewer Agent** (`test_script_reviewer_agent`)

**Role**: Senior Python Code Reviewer

**System Prompt**:
- Reviews pytest scripts for correctness
- Checks PEP 8 compliance
- Identifies bugs and logic errors
- Validates error handling

**Temperature**: `0.4` (precise code review)

### 6. **Test Execution Agent** (`test_execution_agent`)

**Role**: Test Execution Manager

**System Prompt**:
- Executes tests in dependency order
- Captures results and metrics
- Generates comprehensive reports
- Analyzes failures

**Temperature**: `0.3` (factual reporting)

### 7. **Root Agent** (`root_agent`)

**Role**: Orchestration Manager

**System Prompt**:
- Coordinates all agents
- Manages workflow stages
- Handles errors and recovery
- Makes pipeline decisions

**Temperature**: `0.4` (decision making)

## 🔧 How to Customize Prompts

### Option 1: Edit YAML File

```yaml
# prompts/agent_prompts.yaml
test_case_creation_agent:
  system_prompt: |
    You are a Senior QA Engineer...
    
    CUSTOM INSTRUCTION: Always include security test cases
    for authentication and authorization.
    
    For each endpoint, create:
    - 3 positive scenarios (increased from 2)
    - 5 negative scenarios (increased from 3)
    - 3 edge cases
```

### Option 2: Override at Runtime

```python
agent = TestCaseCreationAgent()

# Custom prompt for specific use case
custom_prompt = """
You are a QA engineer specializing in healthcare APIs.
Follow HIPAA compliance guidelines...
"""

response = agent.generate_completion(
    user_prompt="Create test cases for /patients endpoint",
    system_prompt=custom_prompt  # Override default
)
```

### Option 3: Dynamic Prompt Templates

```python
# Create prompt template
template = """
You are a {role} with {years} years of experience.
Your specialty is {specialty}.

{base_instructions}

Additional requirements:
{custom_requirements}
"""

prompt = template.format(
    role="QA Engineer",
    years=10,
    specialty="REST API Testing",
    base_instructions=loader.get_system_prompt('test_case_creation_agent'),
    custom_requirements="Focus on security vulnerabilities"
)
```

## 📊 Prompt Configuration Settings

### Per-Agent Settings

```yaml
validation_agent:
  system_prompt: "..."
  temperature: 0.3      # Low = precise, High = creative
  max_tokens: 2000      # Response length limit
  model: "gpt-4-turbo-preview"  # Optional: override model
```

### Global Settings

```yaml
common:
  model: "gpt-4-turbo-preview"
  retry_attempts: 3
  retry_delay: 2
  timeout: 60
  
  alternative_models:
    fast: "gpt-3.5-turbo"
    powerful: "gpt-4"
```

### Feature Flags

```yaml
features:
  enable_ai_validation: true      # Use AI for validation
  enable_ai_test_generation: true # Use AI for test creation
  enable_ai_code_review: true     # Use AI for code review
  enable_fallback_to_hardcoded: true  # Fallback if AI fails
```

## 🎨 Prompt Engineering Best Practices

### 1. **Clear Role Definition**
```yaml
system_prompt: |
  You are an API Validation Expert specializing in OpenAPI specification compliance.
  # ✅ Specific role with expertise area
```

### 2. **Explicit Responsibilities**
```yaml
Your responsibilities:
1. Validate OpenAPI spec structure
2. Compare spec against Swagger API
3. Verify endpoint paths and methods
# ✅ Numbered, actionable items
```

### 3. **Output Format Specification**
```yaml
Output format: JSON array with fields:
- severity: "critical|warning|info"
- message: "Description"
- suggestion: "How to fix"
# ✅ Defines expected structure
```

### 4. **Temperature Guidelines**
- **0.0 - 0.3**: Factual, deterministic (validation, reporting)
- **0.4 - 0.6**: Balanced (code generation, review)
- **0.7 - 0.9**: Creative (test scenario generation)
- **1.0+**: Very creative (avoid for production)

## 🚀 Migration Path

### Current State (Hardcoded Logic)
```python
class ValidationAgent(BaseAgent):
    def execute(self, spec):
        # Hardcoded validation logic
        issues = self._validate_against_swagger(endpoint, swagger_spec)
        return issues
```

### Enhanced State (AI-Powered)
```python
class ValidationAgentEnhanced(BaseAgent):
    def __init__(self):
        super().__init__(agent_key='validation_agent')
    
    def execute(self, spec, use_ai=True):
        # Hardcoded validation (fast, reliable)
        issues = self._validate_against_swagger(endpoint, swagger_spec)
        
        # AI validation (deep analysis)
        if use_ai:
            ai_issues = self._ai_validate_endpoint(endpoint, swagger_spec)
            issues.extend(ai_issues)
        
        return issues
```

## 📝 Example: Complete AI Agent Flow

```python
# 1. Initialize agent (auto-loads prompts)
agent = TestCaseCreationAgent()

# 2. Agent internally uses prompts
def _generate_with_ai(self, endpoint):
    # System prompt loaded from agent_prompts.yaml
    user_prompt = f"""
    Create test cases for this endpoint:
    {json.dumps(endpoint_data)}
    """
    
    # generate_completion automatically uses:
    # - system_prompt from config
    # - temperature from config
    # - max_tokens from config
    response = self.generate_completion(user_prompt)
    
    return response

# 3. No prompt configuration needed in code!
```

## 🔍 Debugging Prompts

### View Loaded Prompts
```python
from utils.prompt_loader import get_prompt_loader

loader = get_prompt_loader()

# View all configurations
print(loader.prompts)

# View specific agent
config = loader.get_agent_config('validation_agent')
print(f"System Prompt: {config['system_prompt']}")
print(f"Temperature: {config['temperature']}")
print(f"Max Tokens: {config['max_tokens']}")
```

### Test Prompt Changes
```python
# Reload prompts after editing YAML
loader.reload_prompts()

# Test with new prompt
agent = ValidationAgent()
result = agent.execute(spec)
```

## 🎯 Quick Reference

| **What**                    | **Where**                          | **Purpose**                          |
|-----------------------------|------------------------------------|--------------------------------------|
| System Prompts              | `prompts/agent_prompts.yaml`      | Define agent roles & instructions    |
| Prompt Loader               | `utils/prompt_loader.py`          | Load prompts dynamically             |
| Base Agent                  | `agents/base_agent.py`            | Provides `generate_completion()`     |
| Enhanced Agents             | `agents/*_enhanced.py`            | Use AI + hardcoded logic             |
| Original Agents             | `agents/*.py`                     | Hardcoded logic only                 |
| Feature Flags               | `prompts/agent_prompts.yaml`      | Enable/disable AI features           |

## 💡 Pro Tips

1. **Start with hardcoded logic** for critical validations (fast, reliable)
2. **Add AI as enhancement** for deeper analysis (slower, more insights)
3. **Use feature flags** to toggle AI on/off per environment
4. **Test prompts thoroughly** before production use
5. **Monitor token usage** to control costs
6. **Version control prompts** just like code
7. **Use lower temperature** for deterministic tasks
8. **Use higher temperature** for creative tasks

---

**Next Steps:**
1. ✅ Review `prompts/agent_prompts.yaml` - all prompts defined there
2. ✅ Check `utils/prompt_loader.py` - how prompts are loaded
3. ✅ Compare `validation_agent.py` vs `validation_agent_enhanced.py`
4. 🔧 Migrate other agents to use AI prompts (optional)
5. 🎨 Customize prompts for your specific needs
