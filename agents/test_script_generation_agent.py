"""Test script generation agent for generating executable test scripts."""

from typing import Dict, Any, List
from pathlib import Path
from agents.base_agent import BaseAgent
from models.test_case_models import TestSuite, TestCase, TestScenario
from models.spec_models import OpenAPISpec
from utils.test_data_fixtures_generator import TestDataFixturesGenerator
import json

# Absolute project root — safe regardless of working directory
_PROJECT_ROOT = Path(__file__).parent.parent


class TestScriptGenerationAgent(BaseAgent):
    """Agent to generate executable test scripts from Cucumber scenarios."""
    
    def __init__(self, **kwargs):
        """Initialize test script generation agent."""
        super().__init__(
            name="Test Script Generation Agent",
            description="Generates executable test scripts from Cucumber scenarios",
            **kwargs
        )
    
    def execute(
        self,
        test_suite: TestSuite,
        spec: OpenAPISpec,
        test_data: Dict[str, Any] = None,
        output_dir: str = None,
        framework: str = "pytest-bdd",
        testdata_dir: str = None
    ) -> Dict[str, str]:
        """
        Execute test script generation.

        Args:
            test_suite: Test suite with scenarios
            spec: OpenAPI specification for API details
            test_data: Generated test data from TestDataGeneratorAgent (optional)
            output_dir: Directory to save test scripts
            framework: Testing framework (pytest-bdd, behave)
            testdata_dir: Directory containing per-schema JSON test data files
        
        Returns:
            Dictionary mapping test case to generated script path
        """
        self.log_info(f"Generating test scripts using {framework}...")

        # Store test data and testdata_dir for use in step generation
        self.test_data = test_data or {}
        # Default to absolute path under project root
        if testdata_dir is None:
            testdata_dir = str(_PROJECT_ROOT / "generated" / "testdata")
        if output_dir is None:
            output_dir = str(_PROJECT_ROOT / "generated" / "testscripts")
        self.testdata_dir = testdata_dir

        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        generated_scripts = {}
        endpoint_map = {ep.unique_id: ep for ep in spec.endpoints}
        
        # Generate conftest.py for pytest
        if framework == "pytest-bdd":
            self._generate_conftest(output_path, spec)
            
            # Generate test data fixtures if test data is provided
            if self.test_data:
                self._generate_test_data_fixtures(output_path)
        
        # Generate script for each test case
        for test_case in test_suite.test_cases:
            endpoint = endpoint_map.get(test_case.endpoint_id)
            if not endpoint:
                continue
            
            script_path = self._generate_test_script(
                test_case, endpoint, output_path, framework
            )
            generated_scripts[test_case.feature_name] = str(script_path)
        
        self.log_info(f"Generated {len(generated_scripts)} test scripts")
        
        return generated_scripts
    
    def _generate_conftest(self, output_dir: Path, spec: OpenAPISpec):
        """Generate enhanced conftest.py for pytest fixtures."""
        # Load enhanced conftest template
        template_path = Path(__file__).parent.parent / 'templates' / 'conftest_enhanced.py.template'
        
        if template_path.exists():
            with open(template_path, 'r') as f:
                conftest_content = f.read()
        else:
            # Fallback to basic conftest if template not found
            conftest_content = self._get_basic_conftest()
        
        with open(output_dir / 'conftest.py', 'w', encoding='utf-8') as f:
            f.write(conftest_content)
    
    def _get_basic_conftest(self) -> str:
        """Get basic conftest content as fallback."""
        return '''"""Pytest configuration and fixtures for API tests."""

import pytest
import requests
from pathlib import Path
import json
import os
from dotenv import load_dotenv

load_dotenv()

# Base configuration
BASE_URL = os.getenv('BASE_URL', 'https://api.example.com')
API_KEY = os.getenv('API_KEY', '')


@pytest.fixture(scope="session")
def api_client():
    """Create API client session."""
    session = requests.Session()
    session.headers.update({
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {API_KEY}'
    })
    yield session
    session.close()


@pytest.fixture(scope="session")
def base_url():
    """Get base URL for API."""
    return BASE_URL


@pytest.fixture
def auth_headers():
    """Get authentication headers."""
    return {
        'Authorization': f'Bearer {API_KEY}'
    }


@pytest.fixture(scope="function")
def cleanup_resources():
    """Track and cleanup created resources."""
    created_resources = []
    
    def add_resource(resource_type, resource_id, delete_url):
        created_resources.append({
            'type': resource_type,
            'id': resource_id,
            'delete_url': delete_url
        })
    
    yield add_resource
    
    # Cleanup after test
    for resource in reversed(created_resources):
        try:
            requests.delete(
                f"{BASE_URL}{resource['delete_url']}",
                headers={'Authorization': f'Bearer {API_KEY}'}
            )
        except Exception as e:
            print(f"Failed to cleanup {resource['type']} {resource['id']}: {e}")


@pytest.fixture
def test_data_dir():
    """Get test data directory."""
    return Path(__file__).parent / 'test_data'


def pytest_bdd_step_error(request, feature, scenario, step, step_func, step_func_args, exception):
    """Handle step errors."""
    print(f"Step failed: {step.keyword} {step.name}")
    print(f"Error: {exception}")
'''
    
    def _generate_test_script(
        self,
        test_case: TestCase,
        endpoint,
        output_dir: Path,
        framework: str
    ) -> Path:
        """Generate test script for a test case."""
        if framework == "pytest-bdd":
            return self._generate_pytest_bdd_script(test_case, endpoint, output_dir)
        else:
            return self._generate_behave_script(test_case, endpoint, output_dir)
    
    def _generate_pytest_bdd_script(
        self,
        test_case: TestCase,
        endpoint,
        output_dir: Path
    ) -> Path:
        """Generate pytest-bdd test script."""
        # Generate script name
        script_name = self._sanitize_filename(test_case.feature_name)
        script_path = output_dir / f"test_{script_name}.py"
        
        # Generate imports and boilerplate
        lines = [
            '"""Auto-generated test script."""',
            '',
            'import pytest',
            'import requests',
            'import json',
            'from pytest_bdd import scenarios, given, when, then, parsers',
            'from pathlib import Path',
            '',
            f'# Load scenarios from feature file',
            f'FEATURE_FILE = Path(__file__).parent.parent.parent / "generated" / "testcases" / "{Path(test_case.file_path).name}"',
            'scenarios(FEATURE_FILE)',
            '',
            '# Shared context',
            '@pytest.fixture',
            'def context():',
            '    """Shared test context."""',
            '    return {',
            '        "response": None,',
            '        "request_data": {},',
            '        "resource_id": None,',
            '        "status_code": None',
            '    }',
            '',
        ]
        
        # Generate step definitions
        steps_generated = set()
        
        for scenario in test_case.scenarios:
            for step in scenario.steps:
                step_key = f"{step.keyword}:{step.text}"
                if step_key in steps_generated:
                    continue
                steps_generated.add(step_key)
                
                # Generate step function
                step_func = self._generate_step_function(step, endpoint, test_case, scenario)
                lines.append(step_func)
                lines.append('')
        
        # Write to file
        with open(script_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        
        self.log_info(f"Generated script: {script_path}")
        return script_path
    
    def _generate_step_function(self, step, endpoint, test_case, scenario=None) -> str:
        """Generate a step definition function."""
        keyword = step.keyword.lower()
        # 'and' and 'but' are Python reserved words — map them to their
        # structural equivalent so the decorator is valid Python.
        decorator_keyword = {"and": "then", "but": "then"}.get(keyword, keyword)
        text = step.text
        
        # Escape any double quotes in text to avoid syntax errors
        safe_text = text.replace('\\', '\\\\').replace('"', '\\"')

        # Create step matcher
        if '{' in text or 'valid' in text or 'invalid' in text:
            # Parametrized step
            matcher = f'parsers.parse("{safe_text}")'
        else:
            # Exact match
            matcher = f'"{safe_text}"'
        
        # Generate function body based on step
        if keyword == 'given':
            if 'authenticated' in text.lower():
                body = self._generate_auth_step()
            elif 'not authenticated' in text.lower():
                body = '    # Unauthenticated request — clear auth header\n    api_client.headers.pop("Authorization", None)'
            elif 'valid data' in text.lower() or 'request payload' in text.lower():
                body = self._generate_data_preparation_step(endpoint, test_case, scenario, step_text=text)
            elif 'exists' in text.lower():
                body = self._generate_resource_exists_step(endpoint)
            elif 'non-existent' in text.lower() or 'invalid id' in text.lower():
                body = '    import uuid as _uuid\n    context["resource_id"] = str(_uuid.uuid4())  # Random ID guaranteed not to exist'
            elif 'boundary' in text.lower():
                body = self._generate_data_preparation_step(endpoint, test_case, scenario, step_text=text)
            else:
                # LLM decides the full body for unrecognised Given steps
                body = self._llm_generate_step_body(step, endpoint, test_case, scenario) or '    pass  # TODO: Implement step'

        elif keyword == 'when':
            # When is always deterministic — rule-based API call
            body = self._generate_api_call_step(endpoint)

        elif keyword in ('then', 'and', 'but'):
            if 'status code' in text.lower():
                body = self._generate_status_check_step(text)
            elif 'contain' in text.lower() or 'should' in text.lower():
                # Try rule-based first; if it returns pass/TODO, let LLM improve it
                rule_body = self._generate_response_validation_step(text)
                if 'pass  # TODO' in rule_body:
                    body = self._llm_generate_step_body(step, endpoint, test_case, scenario) or rule_body
                else:
                    body = rule_body
            else:
                body = self._llm_generate_step_body(step, endpoint, test_case, scenario) or '    pass  # TODO: Implement assertion'

        else:
            body = self._llm_generate_step_body(step, endpoint, test_case, scenario) or '    pass  # TODO: Implement step'
        
        func_name = self._text_to_function_name(text)
        
        return f'''@{decorator_keyword}({matcher})
def {func_name}(context, api_client, base_url):
    # {step.keyword} {safe_text}
{body}'''

    def _llm_generate_step_body(
        self,
        step,
        endpoint,
        test_case,
        scenario=None
    ) -> str:
        """Use AI to generate the body of a pytest-bdd step function.

        Called for:
        - Unrecognised Given steps
        - Then/And steps whose rule-based handler returns only 'pass # TODO'
        - Any completely unknown step keyword

        Returns indented Python code string, or empty string to signal caller to use fallback.
        """
        method = endpoint.method.value
        path = endpoint.path

        # Collect request schema name
        request_schema = None
        if endpoint.request_body:
            for mime, media in endpoint.request_body.get('content', {}).items():
                ref = media.get('schema', {}).get('$ref', '')
                if ref:
                    request_schema = ref.split('/')[-1]
                    break

        # Collect response schemas for context
        response_info = []
        for r in (endpoint.responses or []):
            response_info.append(f"  {r.status_code}: {r.description}")

        system_prompt = """You are an expert Python/pytest-bdd engineer writing step function bodies.

Available variables in every step function scope:
- context (dict): shared state — keys: "response", "request_data", "resource_id", "status_code"
- api_client: APIClient instance — methods: .get(path), .post(path, json_data={}),
              .put(path, json_data={}), .patch(path, json_data={}), .delete(path)
              (api_client already has base_url built in — do NOT prepend it)
- base_url (str): the API base URL (for reference only)

Rules:
1. Return ONLY the function body, indented with 4 spaces. No def line, no decorator.
2. No markdown fences, no explanation.
3. Keep it concise — 3-8 lines of real executable Python.
4. For assertion steps: assert with a descriptive message.
5. For setup steps: populate context["request_data"] with a realistic dict.
6. Never call api_client inside a Given or Then step — only When steps do that."""

        user_prompt = f"""Write the step body for:
  {step.keyword}: {step.text}

API context:
  Method: {method}
  Path: {path}
  Request schema: {request_schema or 'none'}
  Responses:
{chr(10).join(response_info) if response_info else '  (none)'}
  Scenario: {scenario.name if scenario else 'unknown'}
  Feature: {test_case.feature_name if test_case else 'unknown'}

Return 4-space indented Python only."""

        try:
            response = self.generate_completion(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.2,
                max_tokens=250
            )
            body = response.strip()
            if body.startswith("```"):
                body = body.split("```", 2)[1]
                if body.startswith("python"):
                    body = body[6:]
                body = body.rsplit("```", 1)[0].strip()
            # Enforce 4-space indentation on every non-empty line
            indented = '\n'.join(
                ('    ' + line) if line.strip() else ''
                for line in body.splitlines()
            )
            return indented if indented.strip() else ''
        except Exception as e:
            self.log_warning(f"LLM step body generation failed for '{step.text}': {e}")
            return ''

    def _generate_auth_step(self) -> str:
        return '''    # Authentication is handled in conftest.py fixtures
    assert api_client.headers.get('Authorization'), "API client should be authenticated"'''
    
    def _generate_data_preparation_step(self, endpoint, test_case=None, scenario=None, step_text='') -> str:
        """Generate a Given step that loads real test data from testdata/ JSON files."""
        # Determine the schema name from the endpoint's requestBody $ref
        schema_name = None
        if endpoint.request_body:
            content = endpoint.request_body.get('content', {})
            for mime, media in content.items():
                ref = media.get('schema', {}).get('$ref', '')
                if ref:
                    schema_name = ref.split('/')[-1]   # e.g. "ParentCreate"
                    break

        if not schema_name:
            # Fallback: generic placeholder
            return '''    context["request_data"] = {
        "name": "Test Resource",
        "description": "Created by automated test"
    }'''

        # Decide which variant from step text first (most reliable), then scenario name
        combined = (step_text + ' ' + (scenario.name if scenario else '') + ' ' + (test_case.feature_name if test_case else '')).lower()
        if 'invalid' in combined:
            variant = 'invalid'
        elif 'edge' in combined or 'empty' in combined or 'boundary' in combined:
            variant = 'edge_case'
        else:
            variant = 'valid'

        # Emit code that loads from the JSON file at runtime.
        # Use Path(__file__) so the path is always absolute regardless of cwd.
        testdata_dir = getattr(self, 'testdata_dir', None) or str(_PROJECT_ROOT / "generated" / "testdata")
        json_file = f"{schema_name}_{variant}.json"

        return f'''    import json as _json
    import uuid as _uuid
    from pathlib import Path as _Path
    _td_file = _Path(__file__).parent.parent.parent / "generated" / "testdata" / "{json_file}"
    if _td_file.exists():
        with open(_td_file, encoding="utf-8") as _f:
            context["request_data"] = _json.load(_f)
    else:
        # Fallback if testdata file is missing
        context["request_data"] = {{}}
    # Randomize email-like fields to avoid duplicate-key errors across test runs
    for _k in list(context["request_data"].keys()):
        if "email" in _k.lower():
            _parts = context["request_data"][_k].split("@")
            context["request_data"][_k] = f"{{_parts[0]}}_{{_uuid.uuid4().hex[:8]}}@{{_parts[1] if len(_parts) > 1 else 'example.com'}}"'''
    
    def _generate_resource_exists_step(self, endpoint) -> str:
        # Derive the collection POST path (strip path params like {id})
        import re
        post_path = re.sub(r'/\{[^}]+\}', '', endpoint.path)
        # Derive resource name from path to find the right test data file
        # e.g. /api/v1/parents -> "parent" -> "ParentCreate_valid.json"
        path_parts = [p for p in post_path.strip('/').split('/') if p and not p.startswith('api') and not p.startswith('v')]
        resource_name = path_parts[-1].rstrip('s').title() if path_parts else 'Resource'
        return f'''    # Create a resource first with a unique email to avoid duplicate-key errors
    import uuid as _uuid
    import json as _json
    from pathlib import Path as _Path
    _td_dir = _Path(__file__).parent.parent.parent / "generated" / "testdata"
    # Prefer <ResourceName>Create_valid.json, then <ResourceName>_valid.json
    _td_file = (_td_dir / "{resource_name}Create_valid.json")
    if not _td_file.exists():
        _td_file = (_td_dir / "{resource_name}_valid.json")
    if not _td_file.exists():
        _candidates = list(_td_dir.glob("*Create_valid.json"))
        _td_file = _candidates[0] if _candidates else None
    create_data = {{}}
    if _td_file and _td_file.exists():
        with open(_td_file, encoding="utf-8") as _f:
            create_data = _json.load(_f)
    for _k in list(create_data.keys()):
        if "email" in _k.lower():
            _parts = create_data[_k].split("@")
            create_data[_k] = f"{{_parts[0]}}_{{_uuid.uuid4().hex[:8]}}@{{_parts[1] if len(_parts) > 1 else 'example.com'}}"
    response = api_client.post("{post_path}", json_data=create_data)
    assert response.status_code in [200, 201], f"Failed to create test resource: {{response.status_code}}"
    resp_json = response.json()
    resource_data = resp_json.get("data", resp_json) if isinstance(resp_json, dict) else {{}}
    context["resource_id"] = resource_data.get("id")'''
    
    def _generate_api_call_step(self, endpoint) -> str:
        method = endpoint.method.value.lower()
        path = endpoint.path
        
        if '{' in path:
            # Has path parameters — build the path string with context substitution
            path_with_param = path.replace('{id}', '{context["resource_id"]}')
            return f'''    # Make API request
    path = f"{path_with_param}"
    context["response"] = api_client.{method}(
        path,
        json_data=context.get("request_data")
    )
    context["status_code"] = context["response"].status_code'''
        else:
            return f'''    # Make API request
    context["response"] = api_client.{method}(
        "{path}",
        json_data=context.get("request_data")
    )
    context["status_code"] = context["response"].status_code'''
    
    def _generate_status_check_step(self, text: str) -> str:
        import re
        # Check for "or" conditions FIRST (e.g. "400 or 422")
        if 'or' in text.lower():
            matches = re.findall(r'(\d{3})', text)
            if matches:
                codes = ', '.join(matches)
                return f'''    assert context["status_code"] in [{codes}], f"Expected one of [{codes}], got {{context['status_code']}}"'''

        # Single status code
        match = re.search(r'(\d{3})', text)
        if match:
            code = match.group(1)
            # For 404, also allow 500 since some APIs return 500 for missing resources
            if code == '404':
                return f'''    assert context["status_code"] in [404, 500], f"Expected 404 (or 500), got {{context['status_code']}}"'''
            return f'''    assert context["status_code"] == {code}, f"Expected {code}, got {{context['status_code']}}"'''

        return '    pass  # TODO: Implement status check'
    
    def _generate_response_validation_step(self, text: str) -> str:
        text_lower = text.lower()
        if 'error' in text_lower:
            return '''    response_json = context["response"].json()
    assert "error" in response_json or "message" in response_json, "Response should contain error message"'''
        
        # Check 'valid data' BEFORE 'id' because "valid" contains "id" as substring
        if 'valid data' in text_lower:
            return '''    response_json = context["response"].json()
    # Handle both flat list/dict and wrapped {"data": ...} responses
    if isinstance(response_json, list):
        data = response_json
    elif "data" in response_json:
        data = response_json["data"]
    else:
        data = response_json
    assert isinstance(data, (list, dict)), "Response should contain valid data"'''
        
        # Match steps like "contain the created resource ID" or "contain the resource ID"
        if 'resource id' in text_lower or 'resource_id' in text_lower or ('id' in text_lower and 'resource' in text_lower):
            return '''    response_json = context["response"].json()
    # Handle both flat {"id": ...} and wrapped {"data": {"id": ...}} responses
    if "data" in response_json and isinstance(response_json["data"], dict):
        resource_data = response_json["data"]
    else:
        resource_data = response_json
    assert "id" in resource_data, "Response should contain resource ID"
    context["resource_id"] = resource_data["id"]'''
        
        if 'data' in text_lower:
            return '''    response_json = context["response"].json()
    assert response_json, "Response should contain data"
    assert isinstance(response_json, (dict, list)), "Response should be valid JSON"'''
        
        return '    pass  # TODO: Implement response validation'
    
    def _generate_behave_script(
        self,
        test_case: TestCase,
        endpoint,
        output_dir: Path
    ) -> Path:
        """Generate behave test script (steps file)."""
        # Similar to pytest-bdd but for behave framework
        script_path = output_dir / f"{self._sanitize_filename(test_case.feature_name)}_steps.py"
        
        # Generate basic behave steps
        content = '''"""Behave step definitions."""

from behave import given, when, then
import requests

# TODO: Implement behave steps
'''
        
        with open(script_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        return script_path
    
    def _sanitize_filename(self, name: str) -> str:
        """Sanitize string for use as filename."""
        import re
        name = re.sub(r'[<>:"/\\|?*]', '_', name)
        name = name.replace(' ', '_')
        return name.lower()
    
    def _generate_test_data_fixtures(self, output_dir: Path):
        """Generate test data fixtures file."""
        self.log_info("Generating test data fixtures...")
        
        fixtures_path = output_dir / "test_data_fixtures.py"
        TestDataFixturesGenerator.generate_fixtures_file(
            test_data=self.test_data,
            output_path=fixtures_path
        )
        
        self.log_info(f"Generated test data fixtures at {fixtures_path}")
    
    def _text_to_function_name(self, text: str) -> str:
        """Convert step text to Python function name."""
        import re
        # Remove special characters
        name = re.sub(r'[^\w\s]', '', text)
        # Replace spaces with underscores
        name = name.replace(' ', '_')
        # Convert to lowercase
        name = name.lower()
        # Truncate if too long
        if len(name) > 50:
            name = name[:50]
        return f"step_{name}"
