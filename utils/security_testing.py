"""Security testing utilities for API security validation."""

import pytest
from typing import Dict, Any, List, Optional
from utils.api_client import APIClient
import re


class SecurityTester:
    """Security testing utility."""
    
    # Common SQL injection payloads
    SQL_INJECTION_PAYLOADS = [
        "' OR '1'='1",
        "'; DROP TABLE users--",
        "' OR 1=1--",
        "admin'--",
        "' UNION SELECT NULL--"
    ]
    
    # Common XSS payloads
    XSS_PAYLOADS = [
        "<script>alert('XSS')</script>",
        "<img src=x onerror=alert('XSS')>",
        "javascript:alert('XSS')",
        "<svg onload=alert('XSS')>",
    ]
    
    # Path traversal payloads
    PATH_TRAVERSAL_PAYLOADS = [
        "../../../etc/passwd",
        "..\\..\\..\\windows\\system32\\config\\sam",
        "....//....//....//etc/passwd"
    ]
    
    @staticmethod
    def test_sql_injection(
        api_client: APIClient,
        endpoint: str,
        field_name: str,
        method: str = "POST"
    ):
        """
        Test endpoint for SQL injection vulnerabilities.
        
        Args:
            api_client: API client instance
            endpoint: Endpoint to test
            field_name: Field name to inject payload into
            method: HTTP method
        
        Raises:
            AssertionError: If SQL injection vulnerability detected
        """
        for payload in SecurityTester.SQL_INJECTION_PAYLOADS:
            data = {field_name: payload}
            
            if method == "GET":
                response = api_client.get(endpoint, params=data)
            elif method == "POST":
                response = api_client.post(endpoint, json=data)
            else:
                raise ValueError(f"Unsupported method: {method}")
            
            # Should return 400 (bad request) or 422 (validation error)
            # NOT 200 or 500 (which might indicate vulnerability)
            assert response.status_code in [400, 422], (
                f"Potential SQL injection vulnerability: "
                f"Payload '{payload}' returned status {response.status_code}"
            )
            
            # Response shouldn't contain SQL error messages
            response_text = response.text.lower()
            sql_error_indicators = ['sql', 'syntax error', 'mysql', 'postgresql', 'oracle']
            
            for indicator in sql_error_indicators:
                assert indicator not in response_text, (
                    f"SQL error message detected in response for payload: {payload}"
                )
    
    @staticmethod
    def test_xss(
        api_client: APIClient,
        endpoint: str,
        field_name: str,
        method: str = "POST"
    ):
        """
        Test endpoint for XSS vulnerabilities.
        
        Args:
            api_client: API client instance
            endpoint: Endpoint to test
            field_name: Field name to inject payload into
            method: HTTP method
        """
        for payload in SecurityTester.XSS_PAYLOADS:
            data = {field_name: payload}
            
            if method == "POST":
                response = api_client.post(endpoint, json=data)
            elif method == "GET":
                # Read back the data
                create_response = api_client.post(endpoint, json=data)
                if create_response.status_code in [200, 201]:
                    resource_id = create_response.json().get('id')
                    response = api_client.get(f"{endpoint}/{resource_id}")
                else:
                    continue
            
            # Payload should be escaped/sanitized in response
            if response.status_code == 200:
                response_text = response.text
                
                # Check if payload is returned unescaped
                assert payload not in response_text or \
                       payload.replace('<', '&lt;').replace('>', '&gt;') in response_text, (
                    f"Potential XSS vulnerability: Payload '{payload}' returned unescaped"
                )
    
    @staticmethod
    def test_path_traversal(
        api_client: APIClient,
        endpoint: str,
        param_name: str = "file"
    ):
        """
        Test endpoint for path traversal vulnerabilities.
        
        Args:
            api_client: API client instance
            endpoint: Endpoint to test (e.g., /files/download)
            param_name: Parameter name for file path
        """
        for payload in SecurityTester.PATH_TRAVERSAL_PAYLOADS:
            params = {param_name: payload}
            response = api_client.get(endpoint, params=params)
            
            # Should return 400 or 404, not 200 with file contents
            assert response.status_code in [400, 404, 422], (
                f"Potential path traversal vulnerability: "
                f"Payload '{payload}' returned status {response.status_code}"
            )
            
            # Response shouldn't contain sensitive file contents
            response_text = response.text.lower()
            sensitive_indicators = ['root:', 'password', 'private key']
            
            for indicator in sensitive_indicators:
                assert indicator not in response_text, (
                    f"Sensitive data exposed via path traversal: {payload}"
                )
    
    @staticmethod
    def test_authentication_required(
        api_client: APIClient,
        endpoint: str,
        method: str = "GET"
    ):
        """
        Test that endpoint requires authentication.
        
        Args:
            api_client: API client instance
            endpoint: Endpoint to test
            method: HTTP method
        """
        # Remove auth token
        original_headers = api_client.session.headers.copy()
        
        if 'Authorization' in api_client.session.headers:
            del api_client.session.headers['Authorization']
        
        try:
            if method == "GET":
                response = api_client.get(endpoint)
            elif method == "POST":
                response = api_client.post(endpoint, json={})
            elif method == "DELETE":
                response = api_client.delete(endpoint)
            
            # Should return 401 Unauthorized
            assert response.status_code == 401, (
                f"Endpoint {endpoint} doesn't require authentication "
                f"(returned {response.status_code})"
            )
        finally:
            # Restore headers
            api_client.session.headers.update(original_headers)
    
    @staticmethod
    def test_authorization(
        api_client: APIClient,
        endpoint: str,
        method: str = "GET",
        regular_user_token: str = None,
        admin_required: bool = True
    ):
        """
        Test authorization (user can't access admin resources).
        
        Args:
            api_client: API client instance
            endpoint: Endpoint to test
            method: HTTP method
            regular_user_token: Regular user token (non-admin)
            admin_required: Whether endpoint requires admin
        """
        if not regular_user_token:
            pytest.skip("Regular user token not provided")
        
        # Use regular user token
        original_auth = api_client.session.headers.get('Authorization')
        api_client.session.headers['Authorization'] = f'Bearer {regular_user_token}'
        
        try:
            if method == "GET":
                response = api_client.get(endpoint)
            elif method == "POST":
                response = api_client.post(endpoint, json={})
            elif method == "DELETE":
                response = api_client.delete(endpoint)
            
            if admin_required:
                # Should return 403 Forbidden
                assert response.status_code == 403, (
                    f"Regular user can access admin endpoint {endpoint} "
                    f"(returned {response.status_code})"
                )
        finally:
            # Restore original auth
            if original_auth:
                api_client.session.headers['Authorization'] = original_auth
    
    @staticmethod
    def test_input_validation(
        api_client: APIClient,
        endpoint: str,
        field_tests: Dict[str, List[Any]]
    ):
        """
        Test input validation for various field types.
        
        Args:
            api_client: API client instance
            endpoint: Endpoint to test
            field_tests: Dict mapping field names to invalid test values
        
        Example:
            field_tests = {
                'email': ['not_an_email', 123, ''],
                'age': [-1, 'abc', 999],
                'phone': ['123', 'abc']
            }
        """
        for field_name, invalid_values in field_tests.items():
            for invalid_value in invalid_values:
                data = {field_name: invalid_value}
                response = api_client.post(endpoint, json=data)
                
                # Should return 400 or 422 for invalid input
                assert response.status_code in [400, 422], (
                    f"Field '{field_name}' accepts invalid value '{invalid_value}' "
                    f"(returned {response.status_code})"
                )
    
    @staticmethod
    def test_rate_limiting(
        api_client: APIClient,
        endpoint: str,
        requests_count: int = 150,
        expect_rate_limit: bool = True
    ):
        """
        Test rate limiting is enforced.
        
        Args:
            api_client: API client instance
            endpoint: Endpoint to test
            requests_count: Number of requests to make
            expect_rate_limit: Whether rate limiting should trigger
        """
        rate_limited = False
        
        for _ in range(requests_count):
            response = api_client.get(endpoint)
            
            if response.status_code == 429:
                rate_limited = True
                break
        
        if expect_rate_limit:
            assert rate_limited, (
                f"Rate limiting not enforced after {requests_count} requests"
            )


# ============================================================================
# pytest Fixtures
# ============================================================================

@pytest.fixture
def security_tester():
    """Fixture providing security tester."""
    return SecurityTester()


@pytest.fixture(scope="session")
def regular_user_token():
    """Get regular user token for authorization tests."""
    import os
    return os.getenv('REGULAR_USER_TOKEN')
