"""Mock API server for unit testing without live API.

Provides mock responses for common API endpoints using responses library.
"""

import responses
from typing import Dict, Any, List, Optional
import json


class MockAPIServer:
    """Mock API server for testing."""
    
    def __init__(self, base_url: str = "https://api.example.com"):
        """Initialize mock server."""
        self.base_url = base_url.rstrip('/')
        self.responses = responses
    
    def start(self):
        """Start mock server."""
        self.responses.start()
    
    def stop(self):
        """Stop mock server."""
        self.responses.stop()
        self.responses.reset()
    
    def __enter__(self):
        """Context manager entry."""
        self.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop()
    
    # ========================================================================
    # Mock Response Helpers
    # ========================================================================
    
    def mock_get(
        self,
        endpoint: str,
        response_data: Any,
        status: int = 200,
        headers: Optional[Dict] = None
    ):
        """Mock GET endpoint."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        
        self.responses.add(
            responses.GET,
            url,
            json=response_data,
            status=status,
            headers=headers or {}
        )
    
    def mock_post(
        self,
        endpoint: str,
        response_data: Any,
        status: int = 201,
        headers: Optional[Dict] = None
    ):
        """Mock POST endpoint."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        
        self.responses.add(
            responses.POST,
            url,
            json=response_data,
            status=status,
            headers=headers or {}
        )
    
    def mock_put(
        self,
        endpoint: str,
        response_data: Any,
        status: int = 200,
        headers: Optional[Dict] = None
    ):
        """Mock PUT endpoint."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        
        self.responses.add(
            responses.PUT,
            url,
            json=response_data,
            status=status,
            headers=headers or {}
        )
    
    def mock_delete(
        self,
        endpoint: str,
        status: int = 204,
        headers: Optional[Dict] = None
    ):
        """Mock DELETE endpoint."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        
        self.responses.add(
            responses.DELETE,
            url,
            status=status,
            headers=headers or {}
        )
    
    def mock_error(
        self,
        endpoint: str,
        status: int,
        error_message: str,
        error_code: Optional[str] = None,
        method: str = "GET"
    ):
        """Mock error response."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        
        error_data = {
            "error": error_message,
            "status": status
        }
        
        if error_code:
            error_data["code"] = error_code
        
        method_map = {
            "GET": responses.GET,
            "POST": responses.POST,
            "PUT": responses.PUT,
            "DELETE": responses.DELETE,
            "PATCH": responses.PATCH
        }
        
        self.responses.add(
            method_map.get(method, responses.GET),
            url,
            json=error_data,
            status=status
        )
    
    # ========================================================================
    # Common Mock Scenarios
    # ========================================================================
    
    def mock_authentication_required(self, endpoint: str, method: str = "GET"):
        """Mock 401 Unauthorized response."""
        self.mock_error(
            endpoint,
            status=401,
            error_message="Authentication required",
            error_code="UNAUTHORIZED",
            method=method
        )
    
    def mock_forbidden(self, endpoint: str, method: str = "GET"):
        """Mock 403 Forbidden response."""
        self.mock_error(
            endpoint,
            status=403,
            error_message="Access forbidden",
            error_code="FORBIDDEN",
            method=method
        )
    
    def mock_not_found(self, endpoint: str, method: str = "GET"):
        """Mock 404 Not Found response."""
        self.mock_error(
            endpoint,
            status=404,
            error_message="Resource not found",
            error_code="NOT_FOUND",
            method=method
        )
    
    def mock_validation_error(
        self,
        endpoint: str,
        field_errors: Dict[str, str],
        method: str = "POST"
    ):
        """Mock 422 Validation Error response."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        
        error_data = {
            "error": "Validation failed",
            "status": 422,
            "code": "VALIDATION_ERROR",
            "fields": field_errors
        }
        
        method_map = {
            "POST": responses.POST,
            "PUT": responses.PUT,
            "PATCH": responses.PATCH
        }
        
        self.responses.add(
            method_map.get(method, responses.POST),
            url,
            json=error_data,
            status=422
        )
    
    def mock_server_error(self, endpoint: str, method: str = "GET"):
        """Mock 500 Internal Server Error."""
        self.mock_error(
            endpoint,
            status=500,
            error_message="Internal server error",
            error_code="INTERNAL_ERROR",
            method=method
        )
    
    def mock_rate_limit(self, endpoint: str, method: str = "GET"):
        """Mock 429 Rate Limit Exceeded."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        
        method_map = {
            "GET": responses.GET,
            "POST": responses.POST,
            "PUT": responses.PUT,
            "DELETE": responses.DELETE
        }
        
        self.responses.add(
            method_map.get(method, responses.GET),
            url,
            json={"error": "Rate limit exceeded", "retry_after": 60},
            status=429,
            headers={"Retry-After": "60"}
        )
    
    # ========================================================================
    # Resource-Specific Mocks
    # ========================================================================
    
    def mock_list_endpoint(
        self,
        endpoint: str,
        items: List[Dict],
        total: Optional[int] = None,
        page: int = 1,
        page_size: int = 10
    ):
        """Mock paginated list endpoint."""
        if total is None:
            total = len(items)
        
        response_data = {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "has_next": (page * page_size) < total
        }
        
        self.mock_get(endpoint, response_data)
    
    def mock_create_endpoint(
        self,
        endpoint: str,
        created_resource: Dict,
        status: int = 201
    ):
        """Mock resource creation endpoint."""
        self.mock_post(endpoint, created_resource, status)
    
    def mock_update_endpoint(
        self,
        endpoint: str,
        updated_resource: Dict,
        status: int = 200
    ):
        """Mock resource update endpoint."""
        self.mock_put(endpoint, updated_resource, status)
    
    def mock_delete_endpoint(
        self,
        endpoint: str,
        status: int = 204
    ):
        """Mock resource deletion endpoint."""
        self.mock_delete(endpoint, status)


# ============================================================================
# pytest Fixtures
# ============================================================================

import pytest


@pytest.fixture
def mock_api():
    """Fixture providing mock API server."""
    mock = MockAPIServer()
    mock.start()
    yield mock
    mock.stop()


@pytest.fixture
def mock_api_with_auth(mock_api):
    """Fixture providing mock API with authentication."""
    # Mock successful authentication
    mock_api.mock_post(
        '/auth/login',
        response_data={"token": "mock_token_123", "expires_in": 3600}
    )
    
    # Mock token validation
    mock_api.mock_get(
        '/auth/validate',
        response_data={"valid": True, "user_id": "user_123"}
    )
    
    return mock_api
