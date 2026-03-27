"""Models for OpenAPI specification handling."""

from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field
from enum import Enum


class HTTPMethod(str, Enum):
    """HTTP methods."""
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"


class ParameterLocation(str, Enum):
    """Parameter location in request."""
    PATH = "path"
    QUERY = "query"
    HEADER = "header"
    COOKIE = "cookie"
    BODY = "body"


class APIParameter(BaseModel):
    """Represents an API parameter."""
    name: str
    location: ParameterLocation
    required: bool = False
    schema_type: str = Field(alias="type")
    description: Optional[str] = None
    example: Optional[Any] = None
    enum: Optional[List[Any]] = None
    default: Optional[Any] = None
    
    class Config:
        populate_by_name = True


class APIResponse(BaseModel):
    """Represents an API response."""
    status_code: int
    description: str
    schema: Optional[Dict[str, Any]] = None
    examples: Optional[Dict[str, Any]] = None
    headers: Optional[Dict[str, Any]] = None


class APIEndpoint(BaseModel):
    """Represents an API endpoint."""
    path: str
    method: HTTPMethod
    operation_id: Optional[str] = None
    summary: Optional[str] = None
    description: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    parameters: List[APIParameter] = Field(default_factory=list)
    request_body: Optional[Dict[str, Any]] = None
    responses: List[APIResponse] = Field(default_factory=list)
    security: Optional[List[Dict[str, List[str]]]] = None
    deprecated: bool = False
    
    @property
    def unique_id(self) -> str:
        """Generate unique identifier for endpoint."""
        return f"{self.method.value}:{self.path}"


class EndpointDependency(BaseModel):
    """Represents dependency between endpoints."""
    endpoint: str  # Unique ID of the endpoint
    depends_on: List[str] = Field(default_factory=list)  # List of endpoint IDs
    entity_type: Optional[str] = None  # e.g., "Pet", "Owner"
    parent_entity: Optional[str] = None  # e.g., "Owner" for "Pet"
    dependency_type: str = "create"  # create, read, update, delete
    
    class Config:
        frozen = False


class OpenAPISpec(BaseModel):
    """Represents a complete OpenAPI specification."""
    openapi_version: str = Field(alias="openapi")
    info: Dict[str, Any]
    servers: List[Dict[str, Any]] = Field(default_factory=list)
    paths: Dict[str, Any]
    components: Optional[Dict[str, Any]] = None
    security: Optional[List[Dict[str, List[str]]]] = None
    tags: Optional[List[Dict[str, Any]]] = None
    external_docs: Optional[Dict[str, Any]] = None
    
    # Parsed endpoints
    endpoints: List[APIEndpoint] = Field(default_factory=list)
    dependencies: List[EndpointDependency] = Field(default_factory=list)
    
    class Config:
        populate_by_name = True
