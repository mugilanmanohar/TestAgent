"""Validation agent for OpenAPI spec validation."""

from typing import Dict, Any, List
import requests
from agents.base_agent import BaseAgent
from models.spec_models import OpenAPISpec, APIEndpoint
from models.result_models import ValidationResult, ValidationIssue, ValidationStatus
from utils.openapi_parser import OpenAPIParser
import json


class ValidationAgent(BaseAgent):
    """Agent to validate OpenAPI spec against Swagger API endpoints."""
    
    def __init__(self, **kwargs):
        """Initialize validation agent."""
        super().__init__(
            name="Validation Agent",
            description="Validates OpenAPI spec contracts against Swagger API endpoints",
            **kwargs
        )
        self.parser = OpenAPIParser()
    
    def execute(
        self,
        spec: OpenAPISpec,
        swagger_url: str = None,
        base_url: str = None
    ) -> List[ValidationResult]:
        """
        Execute validation of OpenAPI spec.
        
        Args:
            spec: Parsed OpenAPI specification
            swagger_url: URL to fetch Swagger spec from API
            base_url: Base URL of the API for endpoint validation
        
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
            result = self._validate_endpoint(endpoint, swagger_spec, base_url)
            results.append(result)
            
            if result.status == ValidationStatus.FAILED:
                self.log_warning(
                    f"Validation failed for {endpoint.method.value} {endpoint.path}: "
                    f"{len(result.issues)} issues found"
                )
        
        # Summary
        passed = sum(1 for r in results if r.status == ValidationStatus.PASSED)
        failed = sum(1 for r in results if r.status == ValidationStatus.FAILED)
        
        self.log_info(f"Validation complete: {passed} passed, {failed} failed")
        
        return results
    
    def _fetch_swagger_spec(self, swagger_url: str) -> Dict[str, Any]:
        """Fetch Swagger specification from URL — supports both JSON and YAML responses."""
        try:
            self.log_info(f"Fetching Swagger spec from {swagger_url}")
            response = requests.get(swagger_url, timeout=30)
            response.raise_for_status()
            content_type = response.headers.get('Content-Type', '')
            # Parse as YAML if URL ends in .yaml/.yml or content-type indicates YAML
            if swagger_url.endswith(('.yaml', '.yml')) or 'yaml' in content_type:
                import yaml
                return yaml.safe_load(response.text) or {}
            # Otherwise try JSON first, fall back to YAML
            try:
                return response.json()
            except Exception:
                import yaml
                return yaml.safe_load(response.text) or {}
        except Exception as e:
            self.log_error(f"Failed to fetch Swagger spec: {str(e)}")
            return {}
    
    def _validate_endpoint(
        self,
        endpoint: APIEndpoint,
        swagger_spec: Dict[str, Any] = None,
        base_url: str = None
    ) -> ValidationResult:
        """Validate a single endpoint."""
        issues = []
        checks = {}
        
        # Check 1: Validate against Swagger spec
        if swagger_spec:
            swagger_issues = self._validate_against_swagger(endpoint, swagger_spec)
            issues.extend(swagger_issues)
            checks['swagger_validation'] = len(swagger_issues) == 0
        
        # Check 2: Validate endpoint accessibility (if base_url provided)
        if base_url:
            accessibility_issues = self._validate_endpoint_accessibility(endpoint, base_url)
            issues.extend(accessibility_issues)
            checks['endpoint_accessible'] = len(accessibility_issues) == 0
        
        # Check 3: Validate request/response schemas
        schema_issues = self._validate_schemas(endpoint)
        issues.extend(schema_issues)
        checks['schema_validation'] = len(schema_issues) == 0
        
        # Check 4: Validate error codes
        error_code_issues = self._validate_error_codes(endpoint)
        issues.extend(error_code_issues)
        checks['error_codes_defined'] = len(error_code_issues) == 0
        
        # Determine overall status
        error_issues   = [i for i in issues if i.severity == 'error']
        warning_issues = [i for i in issues if i.severity == 'warning']

        if error_issues:
            status = ValidationStatus.FAILED
        elif warning_issues:
            status = ValidationStatus.WARNING
        else:
            status = ValidationStatus.PASSED
        
        return ValidationResult(
            endpoint_id=endpoint.unique_id,
            status=status,
            issues=issues,
            checks_performed=checks
        )
    
    def _validate_against_swagger(
        self,
        endpoint: APIEndpoint,
        swagger_spec: Dict[str, Any]
    ) -> List[ValidationIssue]:
        """Validate endpoint against Swagger specification."""
        issues = []
        
        # Check if path exists in Swagger
        swagger_paths = swagger_spec.get('paths', {})
        if endpoint.path not in swagger_paths:
            issues.append(ValidationIssue(
                severity='error',
                message=f"Path not found in Swagger spec",
                location=endpoint.path,
                expected=endpoint.path,
                actual=None
            ))
            return issues
        
        # Check if method exists
        path_obj = swagger_paths[endpoint.path]
        method_lower = endpoint.method.value.lower()
        
        if method_lower not in path_obj:
            issues.append(ValidationIssue(
                severity='error',
                message=f"Method not found in Swagger spec",
                location=f"{endpoint.path}.{endpoint.method.value}",
                expected=endpoint.method.value,
                actual=None
            ))
            return issues
        
        swagger_operation = path_obj[method_lower]
        
        # Validate parameters
        spec_params = {p.name: p for p in endpoint.parameters}
        swagger_params = {p['name']: p for p in swagger_operation.get('parameters', [])}
        
        # Check for missing parameters
        for param_name in spec_params:
            if param_name not in swagger_params:
                issues.append(ValidationIssue(
                    severity='warning',
                    message=f"Parameter '{param_name}' not found in Swagger",
                    location=f"{endpoint.path}.parameters",
                    expected=param_name,
                    actual=None
                ))
        
        # Check for extra parameters in Swagger
        for param_name in swagger_params:
            if param_name not in spec_params:
                issues.append(ValidationIssue(
                    severity='warning',
                    message=f"Parameter '{param_name}' in Swagger but not in spec",
                    location=f"{endpoint.path}.parameters",
                    expected=None,
                    actual=param_name
                ))
        
        # Validate response codes
        spec_responses = {r.status_code for r in endpoint.responses}
        swagger_responses = set()
        for code in swagger_operation.get('responses', {}).keys():
            try:
                swagger_responses.add(int(code))
            except ValueError:
                pass
        
        # Check for missing response codes
        for code in spec_responses:
            if code not in swagger_responses:
                issues.append(ValidationIssue(
                    severity='warning',
                    message=f"Response code {code} not found in Swagger",
                    location=f"{endpoint.path}.responses",
                    expected=code,
                    actual=None
                ))
        
        return issues
    
    def _validate_endpoint_accessibility(
        self,
        endpoint: APIEndpoint,
        base_url: str
    ) -> List[ValidationIssue]:
        """Validate that endpoint is accessible."""
        issues = []
        
        # For GET endpoints, try to access (might fail auth, but should get a response)
        if endpoint.method.value == 'GET':
            try:
                url = f"{base_url.rstrip('/')}{endpoint.path}"
                # Replace path parameters with dummy values
                import re
                url = re.sub(r'\{[^}]+\}', '1', url)
                
                response = requests.get(url, timeout=10, allow_redirects=False)
                
                # Any response (including 401, 404) is okay - means endpoint exists
                # Only connection errors are problematic
                
            except requests.ConnectionError:
                issues.append(ValidationIssue(
                    severity='error',
                    message=f"Endpoint not accessible",
                    location=endpoint.path,
                    expected='Accessible endpoint',
                    actual='Connection failed'
                ))
            except Exception:
                # Other errors (timeouts, etc.) are warnings
                issues.append(ValidationIssue(
                    severity='warning',
                    message=f"Could not verify endpoint accessibility",
                    location=endpoint.path
                ))
        
        return issues
    
    def _validate_schemas(self, endpoint: APIEndpoint) -> List[ValidationIssue]:
        """Validate request and response schemas."""
        issues = []
        
        # Check if POST/PUT/PATCH have request body defined
        if endpoint.method.value in ['POST', 'PUT', 'PATCH']:
            if not endpoint.request_body:
                issues.append(ValidationIssue(
                    severity='warning',
                    message=f"No request body defined for {endpoint.method.value} endpoint",
                    location=f"{endpoint.path}.requestBody"
                ))
        
        # Check if responses are defined
        if not endpoint.responses:
            issues.append(ValidationIssue(
                severity='warning',
                message="No responses defined for endpoint",
                location=f"{endpoint.path}.responses"
            ))
        
        return issues
    
    def _validate_error_codes(self, endpoint: APIEndpoint) -> List[ValidationIssue]:
        """Validate that appropriate error codes are defined."""
        issues = []
        
        response_codes = {r.status_code for r in endpoint.responses}
        
        # Common error codes that should be present
        recommended_codes = {400, 401, 403, 404, 500}
        
        # For different methods, different codes are expected
        if endpoint.method.value in ['POST', 'PUT', 'PATCH']:
            recommended_codes.update({422})  # Validation errors
        
        missing_codes = recommended_codes - response_codes
        
        if missing_codes and 0 not in response_codes:  # 0 = default response
            issues.append(ValidationIssue(
                severity='info',
                message=f"Common error codes not defined: {sorted(missing_codes)}",
                location=f"{endpoint.path}.responses",
                expected=list(recommended_codes),
                actual=list(response_codes)
            ))
        
        return issues
