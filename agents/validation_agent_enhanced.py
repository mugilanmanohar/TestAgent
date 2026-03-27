"""Enhanced validation agent with AI-powered validation."""

from typing import Dict, Any, List
import requests
from agents.base_agent import BaseAgent
from models.spec_models import OpenAPISpec, APIEndpoint
from models.result_models import ValidationResult, ValidationIssue, ValidationStatus
from utils.openapi_parser import OpenAPIParser
import json


class ValidationAgentEnhanced(BaseAgent):
    """AI-enhanced agent to validate OpenAPI spec against Swagger API endpoints."""
    
    def __init__(self, **kwargs):
        """Initialize validation agent."""
        super().__init__(
            name="Validation Agent",
            description="Validates OpenAPI spec contracts against Swagger API endpoints",
            agent_key="validation_agent",  # Maps to prompts config
            **kwargs
        )
        self.parser = OpenAPIParser()
    
    def execute(
        self,
        spec: OpenAPISpec,
        swagger_url: str = None,
        base_url: str = None,
        use_ai: bool = True  # Toggle AI-powered validation
    ) -> List[ValidationResult]:
        """
        Execute validation of OpenAPI spec.
        
        Args:
            spec: Parsed OpenAPI specification
            swagger_url: URL to fetch Swagger spec from API
            base_url: Base URL of the API for endpoint validation
            use_ai: Whether to use AI for advanced validation
        
        Returns:
            List of validation results for each endpoint
        """
        self.log_info("Starting OpenAPI spec validation...")
        
        results = []
        
        # Validate against Swagger if URL provided
        swagger_spec = None
        if swagger_url:
            swagger_spec = self._fetch_swagger_spec(swagger_url)
        
        # Validate each endpoint
        for endpoint in spec.endpoints:
            self.log_info(f"Validating endpoint: {endpoint.method.value} {endpoint.path}")
            
            validation_result = ValidationResult(
                endpoint_id=endpoint.unique_id,
                endpoint_path=endpoint.path,
                endpoint_method=endpoint.method.value,
                status=ValidationStatus.PASSED,
                issues=[]
            )
            
            # Run hardcoded validations
            if swagger_spec:
                issues = self._validate_against_swagger(endpoint, swagger_spec)
                validation_result.issues.extend(issues)
            
            if base_url:
                issues = self._validate_endpoint_accessibility(endpoint, base_url)
                validation_result.issues.extend(issues)
            
            # AI-powered validation (enhanced analysis)
            if use_ai and self.prompt_loader.is_feature_enabled('enable_ai_validation'):
                ai_issues = self._ai_validate_endpoint(endpoint, swagger_spec)
                validation_result.issues.extend(ai_issues)
            
            # Update status based on issues
            if validation_result.issues:
                critical_issues = [i for i in validation_result.issues if i.severity == "critical"]
                if critical_issues:
                    validation_result.status = ValidationStatus.FAILED
                else:
                    validation_result.status = ValidationStatus.WARNING
            
            results.append(validation_result)
        
        # Overall summary
        total = len(results)
        passed = sum(1 for r in results if r.status == ValidationStatus.PASSED)
        failed = sum(1 for r in results if r.status == ValidationStatus.FAILED)
        warnings = sum(1 for r in results if r.status == ValidationStatus.WARNING)
        
        self.log_info(f"Validation complete: {passed}/{total} passed, {failed} failed, {warnings} warnings")
        
        return results
    
    def _ai_validate_endpoint(
        self,
        endpoint: APIEndpoint,
        swagger_spec: Dict[str, Any] = None
    ) -> List[ValidationIssue]:
        """
        Use AI to perform advanced validation analysis.
        
        Args:
            endpoint: API endpoint to validate
            swagger_spec: Swagger specification for comparison
        
        Returns:
            List of validation issues found by AI
        """
        try:
            # Prepare endpoint data for AI analysis
            endpoint_data = {
                "path": endpoint.path,
                "method": endpoint.method.value,
                "summary": endpoint.summary,
                "parameters": [
                    {
                        "name": p.name,
                        "in": p.location,
                        "required": p.required,
                        "schema": p.schema
                    }
                    for p in endpoint.parameters
                ],
                "request_body": endpoint.request_body,
                "responses": {
                    code: {"description": resp.description, "schema": resp.schema}
                    for code, resp in endpoint.responses.items()
                }
            }
            
            # Create user prompt
            user_prompt = f"""Analyze this API endpoint for potential issues:

{json.dumps(endpoint_data, indent=2)}

Check for:
1. Missing or incomplete documentation
2. Inconsistent parameter definitions
3. Missing error response codes (400, 401, 403, 404, 422, 500)
4. Schema validation issues
5. Security concerns (missing authentication)
6. Best practice violations

Return a JSON array of issues with format:
[
  {{
    "severity": "critical|warning|info",
    "message": "Description of the issue",
    "field": "Field name if applicable",
    "suggestion": "How to fix it"
  }}
]

If no issues found, return empty array []."""

            # Call AI for analysis
            response = self.generate_completion(user_prompt=user_prompt)
            
            # Parse AI response
            ai_results = json.loads(response)
            
            # Convert to ValidationIssue objects
            issues = []
            for item in ai_results:
                issues.append(ValidationIssue(
                    severity=item.get('severity', 'info'),
                    message=item['message'],
                    field=item.get('field'),
                    expected=None,
                    actual=None,
                    suggestion=item.get('suggestion')
                ))
            
            if issues:
                self.log_info(f"AI found {len(issues)} validation issues")
            
            return issues
            
        except Exception as e:
            self.log_warning(f"AI validation failed: {str(e)}")
            return []
    
    def _fetch_swagger_spec(self, swagger_url: str) -> Dict[str, Any]:
        """Fetch Swagger spec from URL — supports both JSON and YAML responses."""
        try:
            response = requests.get(swagger_url, timeout=10)
            response.raise_for_status()
            content_type = response.headers.get('Content-Type', '')
            if swagger_url.endswith(('.yaml', '.yml')) or 'yaml' in content_type:
                import yaml
                return yaml.safe_load(response.text) or {}
            try:
                return response.json()
            except Exception:
                import yaml
                return yaml.safe_load(response.text) or {}
        except Exception as e:
            self.log_error(f"Failed to fetch Swagger spec: {str(e)}")
            return {}
    
    def _validate_against_swagger(
        self,
        endpoint: APIEndpoint,
        swagger_spec: Dict[str, Any]
    ) -> List[ValidationIssue]:
        """Validate endpoint against Swagger spec."""
        issues = []
        
        # Check if path exists in Swagger
        paths = swagger_spec.get('paths', {})
        if endpoint.path not in paths:
            issues.append(ValidationIssue(
                severity="critical",
                message=f"Path {endpoint.path} not found in Swagger API",
                field="path",
                expected=endpoint.path,
                actual="Not found"
            ))
            return issues
        
        # Check if method exists
        path_item = paths[endpoint.path]
        method_lower = endpoint.method.value.lower()
        if method_lower not in path_item:
            issues.append(ValidationIssue(
                severity="critical",
                message=f"Method {endpoint.method.value} not found for path {endpoint.path}",
                field="method",
                expected=endpoint.method.value,
                actual="Not found"
            ))
        
        return issues
    
    def _validate_endpoint_accessibility(
        self,
        endpoint: APIEndpoint,
        base_url: str
    ) -> List[ValidationIssue]:
        """Validate that endpoint is accessible."""
        issues = []
        
        try:
            url = f"{base_url}{endpoint.path}"
            # For GET/HEAD, try direct access
            if endpoint.method.value in ['GET', 'HEAD']:
                response = requests.request(
                    endpoint.method.value,
                    url,
                    timeout=5
                )
                # Accept any response (even 401/404) as long as endpoint responds
                self.log_info(f"Endpoint {url} is accessible (status: {response.status_code})")
        except requests.exceptions.RequestException as e:
            issues.append(ValidationIssue(
                severity="warning",
                message=f"Endpoint may not be accessible: {str(e)}",
                field="accessibility"
            ))
        
        return issues
