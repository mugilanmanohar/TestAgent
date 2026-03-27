"""API client for making HTTP requests to test endpoints."""

import requests
import httpx
from typing import Dict, Any, Optional, List
from models.spec_models import APIEndpoint, HTTPMethod
import json
import logging

logger = logging.getLogger(__name__)


class APIClient:
    """Client for making API requests during testing."""
    
    def __init__(
        self, 
        base_url: str,
        headers: Optional[Dict[str, str]] = None,
        timeout: int = 30,
        verify_ssl: bool = True
    ):
        """Initialize API client."""
        self.base_url = base_url.rstrip('/')
        self.default_headers = headers or {}
        self.timeout = timeout
        self.verify_ssl = verify_ssl
        self.session = requests.Session()
        self.session.headers.update(self.default_headers)
        
        # Store created resources for cleanup
        self.created_resources: Dict[str, List[str]] = {}
    
    def request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        **kwargs
    ) -> requests.Response:
        """Make HTTP request."""
        url = f"{self.base_url}{path}"
        
        request_headers = self.default_headers.copy()
        if headers:
            request_headers.update(headers)
        
        try:
            response = self.session.request(
                method=method.upper(),
                url=url,
                params=params,
                data=data,
                json=json_data,
                headers=request_headers,
                timeout=self.timeout,
                verify=self.verify_ssl,
                **kwargs
            )
            
            logger.info(f"{method.upper()} {url} -> {response.status_code}")
            return response
            
        except requests.RequestException as e:
            logger.error(f"Request failed: {method.upper()} {url} - {str(e)}")
            raise
    
    def get(self, path: str, params: Optional[Dict[str, Any]] = None, **kwargs) -> requests.Response:
        """Make GET request."""
        return self.request('GET', path, params=params, **kwargs)
    
    def post(
        self, 
        path: str, 
        json_data: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> requests.Response:
        """Make POST request."""
        return self.request('POST', path, json_data=json_data, data=data, **kwargs)
    
    def put(
        self, 
        path: str, 
        json_data: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> requests.Response:
        """Make PUT request."""
        return self.request('PUT', path, json_data=json_data, data=data, **kwargs)
    
    def patch(
        self, 
        path: str, 
        json_data: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> requests.Response:
        """Make PATCH request."""
        return self.request('PATCH', path, json_data=json_data, data=data, **kwargs)
    
    def delete(self, path: str, **kwargs) -> requests.Response:
        """Make DELETE request."""
        return self.request('DELETE', path, **kwargs)
    
    def execute_endpoint(
        self,
        endpoint: APIEndpoint,
        path_params: Optional[Dict[str, Any]] = None,
        query_params: Optional[Dict[str, Any]] = None,
        body: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None
    ) -> requests.Response:
        """Execute an endpoint with parameters."""
        # Replace path parameters
        path = endpoint.path
        if path_params:
            for key, value in path_params.items():
                path = path.replace(f"{{{key}}}", str(value))
        
        # Make request based on method
        method_map = {
            HTTPMethod.GET: self.get,
            HTTPMethod.POST: self.post,
            HTTPMethod.PUT: self.put,
            HTTPMethod.PATCH: self.patch,
            HTTPMethod.DELETE: self.delete
        }
        
        method_func = method_map.get(endpoint.method)
        if not method_func:
            raise ValueError(f"Unsupported HTTP method: {endpoint.method}")
        
        # Prepare kwargs
        kwargs = {'headers': headers} if headers else {}
        
        if endpoint.method == HTTPMethod.GET:
            kwargs['params'] = query_params
        else:
            if body:
                kwargs['json_data'] = body
            if query_params:
                kwargs['params'] = query_params
        
        response = method_func(path, **kwargs)
        
        # Track created resources
        if endpoint.method == HTTPMethod.POST and response.status_code in [200, 201]:
            entity_type = endpoint.tags[0] if endpoint.tags else "resource"
            if entity_type not in self.created_resources:
                self.created_resources[entity_type] = []
            
            # Try to extract ID from response
            try:
                response_data = response.json()
                resource_id = response_data.get('id') or response_data.get('_id')
                if resource_id:
                    self.created_resources[entity_type].append(str(resource_id))
            except:
                pass
        
        return response
    
    def validate_response(
        self,
        response: requests.Response,
        expected_status: int,
        expected_schema: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Validate response against expectations."""
        # Check status code
        if response.status_code != expected_status:
            logger.warning(
                f"Status code mismatch: expected {expected_status}, got {response.status_code}"
            )
            return False
        
        # Validate schema if provided
        if expected_schema:
            try:
                response_data = response.json()
                # TODO: Implement JSON schema validation
                # from jsonschema import validate
                # validate(instance=response_data, schema=expected_schema)
            except Exception as e:
                logger.warning(f"Schema validation failed: {str(e)}")
                return False
        
        return True
    
    def cleanup_resources(self, endpoint_map: Optional[Dict[str, APIEndpoint]] = None):
        """Clean up created resources (delete in reverse order)."""
        if not endpoint_map:
            return
        
        logger.info("Cleaning up created resources...")
        
        for entity_type, resource_ids in reversed(list(self.created_resources.items())):
            # Find DELETE endpoint for this entity
            delete_endpoint = None
            for endpoint in endpoint_map.values():
                if (endpoint.method == HTTPMethod.DELETE and 
                    entity_type.lower() in endpoint.path.lower()):
                    delete_endpoint = endpoint
                    break
            
            if delete_endpoint:
                for resource_id in reversed(resource_ids):
                    try:
                        path = delete_endpoint.path.replace('{id}', resource_id)
                        path = delete_endpoint.path.replace('{' + entity_type.lower() + 'Id}', resource_id)
                        self.delete(path)
                        logger.info(f"Deleted {entity_type} {resource_id}")
                    except Exception as e:
                        logger.warning(f"Failed to delete {entity_type} {resource_id}: {str(e)}")
        
        self.created_resources.clear()
    
    def close(self):
        """Close the session."""
        self.session.close()
