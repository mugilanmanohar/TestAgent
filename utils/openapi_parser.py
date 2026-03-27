"""OpenAPI specification parser."""

import yaml
import json
from typing import Dict, Any, List, Optional
from pathlib import Path
from models.spec_models import (
    OpenAPISpec, APIEndpoint, APIParameter, APIResponse,
    HTTPMethod, ParameterLocation
)


class OpenAPIParser:
    """Parse and process OpenAPI specifications."""
    
    def __init__(self, spec_path: Optional[str] = None):
        """Initialize parser with optional spec path."""
        self.spec_path = spec_path
        self.raw_spec: Optional[Dict[str, Any]] = None
        self.parsed_spec: Optional[OpenAPISpec] = None
    
    def load_spec(self, spec_path: Optional[str] = None) -> Dict[str, Any]:
        """Load OpenAPI spec from file."""
        path = spec_path or self.spec_path
        if not path:
            raise ValueError("No spec path provided")
        
        spec_file = Path(path)
        if not spec_file.exists():
            raise FileNotFoundError(f"Spec file not found: {path}")
        
        # Load based on file extension
        with open(spec_file, 'r', encoding='utf-8') as f:
            if spec_file.suffix in ['.yaml', '.yml']:
                self.raw_spec = yaml.safe_load(f)
            elif spec_file.suffix == '.json':
                self.raw_spec = json.load(f)
            else:
                raise ValueError(f"Unsupported file format: {spec_file.suffix}")
        
        return self.raw_spec
    
    def parse(self, spec_data: Optional[Dict[str, Any]] = None) -> OpenAPISpec:
        """Parse OpenAPI spec into structured models."""
        if spec_data:
            self.raw_spec = spec_data
        
        if not self.raw_spec:
            raise ValueError("No spec data to parse")
        
        # Create base OpenAPI spec
        self.parsed_spec = OpenAPISpec(
            openapi=self.raw_spec.get('openapi', '3.0.0'),
            info=self.raw_spec.get('info', {}),
            servers=self.raw_spec.get('servers', []),
            paths=self.raw_spec.get('paths', {}),
            components=self.raw_spec.get('components'),
            security=self.raw_spec.get('security'),
            tags=self.raw_spec.get('tags'),
            external_docs=self.raw_spec.get('externalDocs')
        )
        
        # Parse endpoints
        self.parsed_spec.endpoints = self._parse_endpoints()
        
        return self.parsed_spec
    
    def _parse_endpoints(self) -> List[APIEndpoint]:
        """Parse all endpoints from paths."""
        endpoints = []
        
        for path, path_item in self.raw_spec.get('paths', {}).items():
            for method, operation in path_item.items():
                if method.upper() not in [m.value for m in HTTPMethod]:
                    continue
                
                endpoint = self._parse_endpoint(path, method.upper(), operation, path_item)
                endpoints.append(endpoint)
        
        return endpoints
    
    def _parse_endpoint(
        self, 
        path: str, 
        method: str, 
        operation: Dict[str, Any],
        path_item: Dict[str, Any]
    ) -> APIEndpoint:
        """Parse a single endpoint."""
        # Parse parameters
        parameters = []
        
        # Path-level parameters
        for param in path_item.get('parameters', []):
            parameters.append(self._parse_parameter(param))
        
        # Operation-level parameters
        for param in operation.get('parameters', []):
            parameters.append(self._parse_parameter(param))
        
        # Parse responses
        responses = []
        for status_code, response_data in operation.get('responses', {}).items():
            try:
                code = int(status_code)
            except ValueError:
                code = 0  # Default response
            
            responses.append(APIResponse(
                status_code=code,
                description=response_data.get('description', ''),
                schema=response_data.get('content'),
                examples=response_data.get('examples'),
                headers=response_data.get('headers')
            ))
        
        return APIEndpoint(
            path=path,
            method=HTTPMethod(method),
            operation_id=operation.get('operationId'),
            summary=operation.get('summary'),
            description=operation.get('description'),
            tags=operation.get('tags', []),
            parameters=parameters,
            request_body=operation.get('requestBody'),
            responses=responses,
            security=operation.get('security'),
            deprecated=operation.get('deprecated', False)
        )
    
    def _parse_parameter(self, param_data: Dict[str, Any]) -> APIParameter:
        """Parse a parameter."""
        # Handle $ref
        if '$ref' in param_data:
            param_data = self._resolve_ref(param_data['$ref'])
        
        schema = param_data.get('schema', {})
        
        return APIParameter(
            name=param_data.get('name', ''),
            location=ParameterLocation(param_data.get('in', 'query')),
            required=param_data.get('required', False),
            type=schema.get('type', 'string'),
            description=param_data.get('description'),
            example=param_data.get('example') or schema.get('example'),
            enum=schema.get('enum'),
            default=schema.get('default')
        )
    
    def _resolve_ref(self, ref: str) -> Dict[str, Any]:
        """Resolve $ref pointer."""
        if not ref.startswith('#/'):
            raise ValueError(f"External refs not supported: {ref}")
        
        parts = ref[2:].split('/')
        data = self.raw_spec
        
        for part in parts:
            data = data.get(part, {})
        
        return data
    
    def get_endpoint_by_id(self, endpoint_id: str) -> Optional[APIEndpoint]:
        """Get endpoint by unique ID."""
        if not self.parsed_spec:
            return None
        
        for endpoint in self.parsed_spec.endpoints:
            if endpoint.unique_id == endpoint_id:
                return endpoint
        
        return None
    
    def get_endpoints_by_tag(self, tag: str) -> List[APIEndpoint]:
        """Get all endpoints with a specific tag."""
        if not self.parsed_spec:
            return []
        
        return [ep for ep in self.parsed_spec.endpoints if tag in ep.tags]
    
    def get_schema(self, schema_name: str) -> Optional[Dict[str, Any]]:
        """Get schema from components."""
        if not self.parsed_spec or not self.parsed_spec.components:
            return None
        
        schemas = self.parsed_spec.components.get('schemas', {})
        return schemas.get(schema_name)
