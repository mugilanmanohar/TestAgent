"""Test case creation agent for generating Cucumber test cases."""

from typing import Dict, Any, List, Optional
from agents.base_agent import BaseAgent
from models.spec_models import OpenAPISpec, APIEndpoint, HTTPMethod
from models.test_case_models import TestCase, TestScenario, TestStep, TestType, TestSuite
from models.result_models import ValidationResult
import json
from pathlib import Path

# Absolute project root — safe regardless of working directory
_PROJECT_ROOT = Path(__file__).parent.parent


class TestCaseCreationAgent(BaseAgent):
    """Agent to create Cucumber test cases from validated API specs."""
    
    def __init__(self, **kwargs):
        """Initialize test case creation agent."""
        super().__init__(
            name="Test Case Creation Agent",
            description="Creates Cucumber test cases from validated API specs",
            **kwargs
        )
    
    def execute(
        self,
        spec: OpenAPISpec,
        validation_results: List[ValidationResult],
        execution_order: List[str],
        test_data: Dict[str, Any] = None,
        output_dir: str = None
    ) -> TestSuite:
        """
        Execute test case creation.
        
        Args:
            spec: Parsed OpenAPI specification
            validation_results: Results from validation agent
            execution_order: Dependency-ordered list of endpoint IDs
            test_data: Generated test data from TestDataGeneratorAgent (optional)
            output_dir: Directory to save feature files
        
        Returns:
            TestSuite containing all generated test cases
        """
        self.log_info("Starting test case creation...")
        
        # Store test data for use in scenarios
        self.test_data = test_data or {}
        
        # Create output directory — default to absolute path under project root
        if output_dir is None:
            output_dir = str(_PROJECT_ROOT / "generated" / "testcases")
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        
        # Generate test cases for each endpoint
        test_cases = []
        endpoint_map = {ep.unique_id: ep for ep in spec.endpoints}
        
        for endpoint_id in execution_order:
            endpoint = endpoint_map.get(endpoint_id)
            if not endpoint:
                continue
            
            # Skip if validation failed
            validation = next(
                (v for v in validation_results if v.endpoint_id == endpoint_id),
                None
            )
            if validation and not validation.is_valid:
                self.log_warning(f"Skipping {endpoint_id} - validation failed")
                continue
            
            self.log_info(f"Creating test cases for {endpoint_id}")
            test_case = self._create_test_case_for_endpoint(endpoint, spec)
            test_cases.append(test_case)
            
            # Save feature file
            feature_file = Path(output_dir) / f"{self._sanitize_filename(endpoint.operation_id or endpoint_id)}.feature"
            self._save_feature_file(test_case, feature_file)
            test_case.file_path = str(feature_file)
        
        # Create test suite
        test_suite = TestSuite(
            name=spec.info.get('title', 'API Test Suite'),
            description=spec.info.get('description'),
            test_cases=test_cases,
            execution_order=execution_order
        )
        
        self.log_info(f"Created {len(test_cases)} test cases")
        
        return test_suite
    
    def _create_test_case_for_endpoint(
        self,
        endpoint: APIEndpoint,
        spec: OpenAPISpec
    ) -> TestCase:
        """Create test case for a single endpoint."""
        # Create feature
        feature_name = endpoint.summary or f"{endpoint.method.value} {endpoint.path}"
        
        test_case = TestCase(
            feature_name=feature_name,
            description=endpoint.description,
            tags=[f"@{tag}" for tag in endpoint.tags] + [f"@{endpoint.method.value.lower()}"],
            endpoint_id=endpoint.unique_id
        )
        
        # Create background if needed
        if endpoint.security:
            test_case.background = [
                TestStep(keyword="Given", text="I am authenticated with valid credentials")
            ]
        
        # Generate scenarios with deterministic rule-based logic (always reliable core)
        scenarios = []
        scenarios.extend(self._generate_positive_scenarios(endpoint, spec))
        scenarios.extend(self._generate_negative_scenarios(endpoint, spec))
        scenarios.extend(self._generate_edge_case_scenarios(endpoint, spec))

        # Let LLM enrich existing names AND decide which extra scenarios are meaningful
        scenarios = self._llm_enrich_scenarios(scenarios, endpoint)
        extra = self._llm_decide_extra_scenarios(endpoint, spec)
        scenarios.extend(extra)
        
        test_case.scenarios = scenarios
        
        return test_case
    
    def _llm_enrich_scenarios(
        self,
        scenarios: List[TestScenario],
        endpoint: APIEndpoint
    ) -> List[TestScenario]:
        """Use AI to improve scenario names and add a description.

        The rule-based scenarios and all their steps are kept exactly as-is.
        LLM only rewrites the 'name' field to be more expressive, and optionally
        adds a one-line description.  Steps are NEVER modified — this guarantees
        the deterministic step definitions always match.
        """
        if not scenarios:
            return scenarios

        system_prompt = """You are an expert BDD test engineer.
You will receive a JSON array of test scenarios (name + test_type only).
Your task: rewrite each scenario 'name' to be more descriptive and human-readable.

Rules:
- Keep the same meaning and test_type — do NOT change what the test does.
- Names should read naturally as a sentence (e.g. "Successfully create a parent with valid data").
- Return a JSON array with the SAME number of items in the SAME ORDER.
- Each item: {"name": "<improved name>"}
- No extra keys, no explanation, ONLY the JSON array."""

        scenario_list = [
            {"name": s.name, "test_type": s.test_type.value}
            for s in scenarios
        ]

        user_prompt = f"""Endpoint: {endpoint.method.value} {endpoint.path}
Summary: {endpoint.summary or ''}

Scenarios to improve:
{json.dumps(scenario_list, indent=2)}

Return a JSON array of {{"name": "..."}} objects (same order)."""

        try:
            response = self.generate_completion(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.4
            )
            cleaned = response.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("```", 2)[1]
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
                cleaned = cleaned.rsplit("```", 1)[0].strip()

            improved = json.loads(cleaned)
            if not isinstance(improved, list) or len(improved) != len(scenarios):
                raise ValueError(f"Expected {len(scenarios)} items, got {len(improved) if isinstance(improved, list) else type(improved)}")

            for scenario, item in zip(scenarios, improved):
                new_name = item.get('name', '').strip()
                if new_name:
                    scenario.name = new_name

            self.log_info(f"LLM enriched {len(scenarios)} scenario names for {endpoint.unique_id}")

        except Exception as e:
            self.log_warning(f"LLM scenario enrichment failed for {endpoint.unique_id}: {e} — keeping rule-based names")

        return scenarios

    def _llm_decide_extra_scenarios(
        self,
        endpoint: APIEndpoint,
        spec: OpenAPISpec
    ) -> List[TestScenario]:
        """Ask LLM to decide which *additional* scenario types are meaningful for this endpoint.

        The LLM picks from a fixed catalogue of safe, deterministic step texts —
        so the generated scenarios always map to existing step definitions.
        Only scenarios that make logical sense for this specific endpoint are added.
        Steps come from the approved catalogue; the LLM only decides WHICH ones to include.
        """
        resource = self._get_resource_name(endpoint)
        method = endpoint.method.value
        has_path_param = '{' in endpoint.path
        has_request_body = bool(endpoint.request_body)
        has_security = bool(endpoint.security)
        response_codes = [r.status_code for r in endpoint.responses] if endpoint.responses else []

        system_prompt = """You are an expert API test strategist.
Given an API endpoint, decide which ADDITIONAL test scenarios (beyond basic positive/negative/edge) are worth adding.

Available scenario catalogue — choose ONLY from these exactly:
1. "missing_auth"      → tests unauthenticated access (only if endpoint has security)
2. "not_found"         → tests GET/PUT/DELETE with non-existent ID (only if path has {id} param)
3. "duplicate_create"  → tests creating a duplicate resource (only for POST endpoints)
4. "boundary_fields"   → tests field boundary values like max-length strings (only for POST/PUT/PATCH)
5. "empty_optional"    → tests omitting all optional fields, only required fields sent (POST/PUT/PATCH)

Return a JSON array of scenario keys to ADD — only those that make logical sense.
Example: ["not_found", "duplicate_create"]
If nothing extra is needed, return: []
Return ONLY the JSON array, no explanation."""

        user_prompt = f"""Endpoint: {method} {endpoint.path}
Summary: {endpoint.summary or ''}
Has path param ({{id}}): {has_path_param}
Has request body: {has_request_body}
Has security requirement: {has_security}
Response codes in spec: {response_codes}
Resource: {resource}

Which extra scenarios from the catalogue should be added?"""

        # Map each catalogue key to a concrete TestScenario with approved step texts
        def _build_scenario(key: str) -> Optional[TestScenario]:
            if key == "missing_auth" and has_security:
                return TestScenario(
                    name=f"Attempt to {self._get_action_verb(endpoint.method)} {resource} without authentication",
                    test_type=TestType.NEGATIVE,
                    tags=["@negative", "@security"],
                    endpoint_id=endpoint.unique_id,
                    priority='P2',
                    steps=[
                        TestStep(keyword="Given", text="I am not authenticated"),
                        TestStep(keyword="When", text=f"I send a {method} request to \"{endpoint.path}\""),
                        TestStep(keyword="Then", text="the response status code should be 401"),
                        TestStep(keyword="And", text="the response should contain an authentication error"),
                    ]
                )
            elif key == "not_found" and has_path_param and endpoint.method != HTTPMethod.POST:
                return TestScenario(
                    name=f"Attempt to {self._get_action_verb(endpoint.method)} a non-existent {resource}",
                    test_type=TestType.NEGATIVE,
                    tags=["@negative"],
                    endpoint_id=endpoint.unique_id,
                    priority='P2',
                    steps=[
                        TestStep(keyword="Given", text="I have a non-existent resource ID"),
                        TestStep(keyword="When", text=f"I send a {method} request to \"{endpoint.path}\" with the invalid ID"),
                        TestStep(keyword="Then", text="the response status code should be 404"),
                        TestStep(keyword="And", text="the response should contain a not found error"),
                    ]
                )
            elif key == "duplicate_create" and endpoint.method == HTTPMethod.POST:
                return TestScenario(
                    name=f"Attempt to create a duplicate {resource}",
                    test_type=TestType.NEGATIVE,
                    tags=["@negative"],
                    endpoint_id=endpoint.unique_id,
                    priority='P2',
                    steps=[
                        TestStep(keyword="Given", text=f"I have valid data for a new {resource}"),
                        TestStep(keyword="When", text=f"I create a new {resource}"),
                        TestStep(keyword="Then", text="the response status code should be 400 or 422"),
                        TestStep(keyword="And", text="the response should contain validation errors"),
                    ]
                )
            elif key == "boundary_fields" and endpoint.method in [HTTPMethod.POST, HTTPMethod.PUT, HTTPMethod.PATCH]:
                return TestScenario(
                    name=f"{self._get_action_verb(endpoint.method).capitalize()} {resource} with boundary field values",
                    test_type=TestType.EDGE_CASE,
                    tags=["@edge_case", "@boundary"],
                    endpoint_id=endpoint.unique_id,
                    priority='P3',
                    steps=[
                        TestStep(keyword="Given", text="I have boundary values for query parameters"),
                        TestStep(keyword="When", text=f"I send a {method} request to \"{endpoint.path}\" with boundary values"),
                        TestStep(keyword="Then", text="the response should handle boundary values correctly"),
                    ]
                )
            elif key == "empty_optional" and endpoint.method in [HTTPMethod.POST, HTTPMethod.PUT, HTTPMethod.PATCH]:
                return TestScenario(
                    name=f"{self._get_action_verb(endpoint.method).capitalize()} {resource} with only required fields",
                    test_type=TestType.POSITIVE,
                    tags=["@positive"],
                    endpoint_id=endpoint.unique_id,
                    priority='P2',
                    steps=[
                        TestStep(keyword="Given", text=f"I have valid data for a new {resource}"),
                        TestStep(keyword="When", text=f"I create a new {resource}"),
                        TestStep(keyword="Then", text=f"the response status code should be {201 if endpoint.method == HTTPMethod.POST else 200}"),
                        TestStep(keyword="And", text="the response should contain the expected data structure"),
                    ]
                )
            return None

        try:
            response = self.generate_completion(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.3
            )
            cleaned = response.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("```", 2)[1]
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
                cleaned = cleaned.rsplit("```", 1)[0].strip()

            chosen_keys = json.loads(cleaned)
            if not isinstance(chosen_keys, list):
                raise ValueError("LLM did not return a list")

            extra: List[TestScenario] = []
            for key in chosen_keys:
                scenario = _build_scenario(str(key).strip())
                if scenario:
                    extra.append(scenario)

            if extra:
                self.log_info(f"LLM added {len(extra)} extra scenarios for {endpoint.unique_id}: {chosen_keys}")
            return extra

        except Exception as e:
            self.log_warning(f"LLM extra scenario selection failed for {endpoint.unique_id}: {e}")
            return []

    def _generate_positive_scenarios(
        self,
        endpoint: APIEndpoint,
        spec: OpenAPISpec
    ) -> List[TestScenario]:
        """Generate positive test scenarios."""
        scenarios = []
        
        # Main happy path scenario
        scenario = TestScenario(
            name=f"Successfully {self._get_action_verb(endpoint.method)} {self._get_resource_name(endpoint)}",
            test_type=TestType.POSITIVE,
            tags=["@positive", "@smoke"],
            endpoint_id=endpoint.unique_id,
            priority='P1'
        )
        
        steps = []
        
        # Given steps - setup
        given_step = self._generate_given_step(endpoint, spec)
        if given_step:
            steps.append(given_step)
        
        # When step - action
        when_step = self._generate_when_step(endpoint, spec, is_positive=True)
        steps.append(when_step)
        
        # Then steps - assertions
        then_steps = self._generate_then_steps(endpoint, is_positive=True)
        steps.extend(then_steps)
        
        scenario.steps = steps
        scenarios.append(scenario)
        
        return scenarios
    
    def _generate_negative_scenarios(
        self,
        endpoint: APIEndpoint,
        spec: OpenAPISpec
    ) -> List[TestScenario]:
        """Generate negative test scenarios."""
        scenarios = []
        
        # Scenario 1: Invalid authentication
        if endpoint.security:
            scenario = TestScenario(
                name=f"Attempt to {self._get_action_verb(endpoint.method)} without authentication",
                test_type=TestType.NEGATIVE,
                tags=["@negative", "@security"],
                endpoint_id=endpoint.unique_id,
                priority='P2'
            )
            
            scenario.steps = [
                TestStep(keyword="Given", text="I am not authenticated"),
                TestStep(
                    keyword="When",
                    text=f"I send a {endpoint.method.value} request to \"{endpoint.path}\""
                ),
                TestStep(keyword="Then", text="the response status code should be 401"),
                TestStep(keyword="And", text="the response should contain an authentication error")
            ]
            
            scenarios.append(scenario)
        
        # Scenario 2: Invalid payload (for POST/PUT/PATCH)
        if endpoint.method in [HTTPMethod.POST, HTTPMethod.PUT, HTTPMethod.PATCH]:
            scenario = TestScenario(
                name=f"Attempt to {self._get_action_verb(endpoint.method)} with invalid payload",
                test_type=TestType.NEGATIVE,
                tags=["@negative", "@validation"],
                endpoint_id=endpoint.unique_id,
                priority='P2'
            )
            
            scenario.steps = [
                TestStep(keyword="Given", text="I have an invalid request payload"),
                TestStep(
                    keyword="When",
                    text=f"I send a {endpoint.method.value} request to \"{endpoint.path}\""
                ),
                TestStep(keyword="Then", text="the response status code should be 400 or 422"),
                TestStep(keyword="And", text="the response should contain validation errors")
            ]
            
            scenarios.append(scenario)
        
        # Scenario 3: Resource not found (for GET/PUT/PATCH/DELETE with ID)
        if '{' in endpoint.path and endpoint.method != HTTPMethod.POST:
            scenario = TestScenario(
                name=f"Attempt to {self._get_action_verb(endpoint.method)} non-existent resource",
                test_type=TestType.NEGATIVE,
                tags=["@negative"],
                endpoint_id=endpoint.unique_id,
                priority='P2'
            )
            
            scenario.steps = [
                TestStep(keyword="Given", text="I have a non-existent resource ID"),
                TestStep(
                    keyword="When",
                    text=f"I send a {endpoint.method.value} request to \"{endpoint.path}\" with the invalid ID"
                ),
                TestStep(keyword="Then", text="the response status code should be 404"),
                TestStep(keyword="And", text="the response should contain a not found error")
            ]
            
            scenarios.append(scenario)
        
        return scenarios
    
    def _generate_edge_case_scenarios(
        self,
        endpoint: APIEndpoint,
        spec: OpenAPISpec
    ) -> List[TestScenario]:
        """Generate edge case scenarios."""
        scenarios = []
        
        # Edge case: Empty string values
        if endpoint.method in [HTTPMethod.POST, HTTPMethod.PUT, HTTPMethod.PATCH]:
            scenario = TestScenario(
                name=f"{self._get_action_verb(endpoint.method).capitalize()} with empty string values",
                test_type=TestType.EDGE_CASE,
                tags=["@edge_case"],
                endpoint_id=endpoint.unique_id,
                priority='P3'
            )
            
            scenario.steps = [
                TestStep(keyword="Given", text="I have a request payload with empty string values"),
                TestStep(
                    keyword="When",
                    text=f"I send a {endpoint.method.value} request to \"{endpoint.path}\""
                ),
                TestStep(keyword="Then", text="the response should handle empty values appropriately")
            ]
            
            scenarios.append(scenario)
        
        # Edge case: Boundary values for query parameters
        query_params = [p for p in endpoint.parameters if p.location.value == 'query']
        if query_params:
            scenario = TestScenario(
                name=f"{self._get_action_verb(endpoint.method).capitalize()} with boundary query parameter values",
                test_type=TestType.EDGE_CASE,
                tags=["@edge_case"],
                endpoint_id=endpoint.unique_id,
                priority='P3'
            )
            
            scenario.steps = [
                TestStep(keyword="Given", text="I have boundary values for query parameters"),
                TestStep(
                    keyword="When",
                    text=f"I send a {endpoint.method.value} request to \"{endpoint.path}\" with boundary values"
                ),
                TestStep(keyword="Then", text="the response should handle boundary values correctly")
            ]
            
            scenarios.append(scenario)
        
        return scenarios
    
    def _generate_given_step(self, endpoint: APIEndpoint, spec: OpenAPISpec) -> TestStep:
        """Generate Given step for scenario."""
        # Check if endpoint needs parent resource
        if endpoint.method == HTTPMethod.POST:
            resource_name = self._get_resource_name(endpoint)
            return TestStep(keyword="Given", text=f"I have valid data for a new {resource_name}")
        
        if '{' in endpoint.path and endpoint.method != HTTPMethod.POST:
            return TestStep(keyword="Given", text=f"a {self._get_resource_name(endpoint)} exists in the system")
        
        return None
    
    def _generate_when_step(
        self,
        endpoint: APIEndpoint,
        spec: OpenAPISpec,
        is_positive: bool = True
    ) -> TestStep:
        """Generate When step for scenario."""
        action = self._get_action_verb(endpoint.method)
        resource = self._get_resource_name(endpoint)
        
        if endpoint.method == HTTPMethod.POST:
            return TestStep(
                keyword="When",
                text=f"I {action} a new {resource}"
            )
        elif endpoint.method in [HTTPMethod.PUT, HTTPMethod.PATCH]:
            return TestStep(
                keyword="When",
                text=f"I {action} the {resource}"
            )
        elif endpoint.method == HTTPMethod.DELETE:
            return TestStep(
                keyword="When",
                text=f"I {action} the {resource}"
            )
        else:  # GET
            return TestStep(
                keyword="When",
                text=f"I {action} the {resource}"
            )
    
    def _generate_then_steps(self, endpoint: APIEndpoint, is_positive: bool = True) -> List[TestStep]:
        """Generate Then steps for scenario."""
        steps = []
        
        if is_positive:
            # Success status code
            success_codes = {
                HTTPMethod.GET: 200,
                HTTPMethod.POST: 201,
                HTTPMethod.PUT: 200,
                HTTPMethod.PATCH: 200,
                HTTPMethod.DELETE: 204
            }
            
            expected_code = success_codes.get(endpoint.method, 200)
            steps.append(TestStep(
                keyword="Then",
                text=f"the response status code should be {expected_code}"
            ))
            
            # Response body checks
            if endpoint.method != HTTPMethod.DELETE:
                steps.append(TestStep(
                    keyword="And",
                    text="the response should contain the expected data structure"
                ))
            
            # Specific checks based on method
            if endpoint.method == HTTPMethod.POST:
                steps.append(TestStep(
                    keyword="And",
                    text="the response should contain the created resource ID"
                ))
            elif endpoint.method == HTTPMethod.GET:
                steps.append(TestStep(
                    keyword="And",
                    text="the response should contain valid data"
                ))
        
        return steps
    
    def _get_action_verb(self, method: HTTPMethod) -> str:
        """Get action verb for HTTP method."""
        verbs = {
            HTTPMethod.GET: "retrieve",
            HTTPMethod.POST: "create",
            HTTPMethod.PUT: "update",
            HTTPMethod.PATCH: "partially update",
            HTTPMethod.DELETE: "delete"
        }
        return verbs.get(method, "access")
    
    def _get_resource_name(self, endpoint: APIEndpoint) -> str:
        """Extract resource name from endpoint."""
        # Try to get from tags
        if endpoint.tags:
            return endpoint.tags[0].lower().rstrip('s')
        
        # Extract from path
        segments = [s for s in endpoint.path.split('/') if s and not s.startswith('{')]
        if segments:
            return segments[-1].rstrip('s')
        
        return "resource"
    
    def _sanitize_filename(self, name: str) -> str:
        """Sanitize string for use as filename."""
        import re
        # Remove or replace invalid characters
        name = re.sub(r'[<>:"/\\|?*]', '_', name)
        # Replace spaces with underscores
        name = name.replace(' ', '_')
        # Convert to lowercase
        name = name.lower()
        return name
    
    def _save_feature_file(self, test_case: TestCase, file_path: Path):
        """Save test case as Gherkin feature file."""
        lines = []
        
        # Feature header
        tags = ' '.join(test_case.tags)
        if tags:
            lines.append(tags)
        
        lines.append(f"Feature: {test_case.feature_name}")
        
        if test_case.description:
            lines.append(f"  {test_case.description}")
        
        lines.append("")
        
        # Background
        if test_case.background:
            lines.append("  Background:")
            for step in test_case.background:
                lines.append(f"    {step.keyword} {step.text}")
            lines.append("")
        
        # Scenarios
        for scenario in test_case.scenarios:
            scenario_tags = ' '.join(scenario.tags)
            if scenario_tags:
                lines.append(f"  {scenario_tags}")
            
            lines.append(f"  Scenario: {scenario.name}")
            
            for step in scenario.steps:
                lines.append(f"    {step.keyword} {step.text}")
                
                if step.data_table:
                    for row in step.data_table:
                        cells = ' | '.join(row.values())
                        lines.append(f"      | {cells} |")
                
                if step.doc_string:
                    lines.append('      """')
                    lines.append(f"      {step.doc_string}")
                    lines.append('      """')
            
            lines.append("")
        
        # Write to file
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        
        self.log_info(f"Saved feature file: {file_path}")
