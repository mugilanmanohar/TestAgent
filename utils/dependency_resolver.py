"""Dependency resolver for determining test execution order."""

import networkx as nx
from typing import List, Dict, Set, Optional, Tuple
from models.spec_models import APIEndpoint, EndpointDependency, HTTPMethod, OpenAPISpec
import re


class DependencyResolver:
    """Resolve dependencies between API endpoints."""
    
    def __init__(self):
        """Initialize dependency resolver."""
        self.dependency_graph = nx.DiGraph()
        self.endpoint_map: Dict[str, APIEndpoint] = {}
        self.dependencies: List[EndpointDependency] = []
    
    def analyze_dependencies(self, spec: OpenAPISpec) -> List[EndpointDependency]:
        """Analyze OpenAPI spec to determine dependencies."""
        self.endpoint_map = {ep.unique_id: ep for ep in spec.endpoints}
        self.dependencies = []
        
        # Build dependency graph
        for endpoint in spec.endpoints:
            self.dependency_graph.add_node(endpoint.unique_id)
        
        # Analyze each endpoint
        for endpoint in spec.endpoints:
            deps = self._analyze_endpoint(endpoint, spec)
            if deps:
                dependency = EndpointDependency(
                    endpoint=endpoint.unique_id,
                    depends_on=deps,
                    entity_type=self._extract_entity_type(endpoint),
                    parent_entity=self._extract_parent_entity(endpoint, spec)
                )
                self.dependencies.append(dependency)
                
                # Add edges to graph
                for dep in deps:
                    self.dependency_graph.add_edge(dep, endpoint.unique_id)
        
        return self.dependencies
    
    def _analyze_endpoint(self, endpoint: APIEndpoint, spec: OpenAPISpec) -> List[str]:
        """Analyze a single endpoint for dependencies."""
        dependencies = []
        
        # POST/PUT/PATCH might depend on other entities
        if endpoint.method in [HTTPMethod.POST, HTTPMethod.PUT, HTTPMethod.PATCH]:
            # Check request body for foreign key references
            if endpoint.request_body:
                foreign_keys = self._extract_foreign_keys(endpoint.request_body, spec)
                for fk in foreign_keys:
                    # Find the CREATE endpoint for this entity
                    create_endpoint = self._find_create_endpoint(fk, spec)
                    if create_endpoint:
                        dependencies.append(create_endpoint)
        
        # Path parameters might indicate dependencies
        if endpoint.method in [HTTPMethod.GET, HTTPMethod.PUT, HTTPMethod.PATCH, HTTPMethod.DELETE]:
            path_deps = self._analyze_path_dependencies(endpoint, spec)
            dependencies.extend(path_deps)
        
        return list(set(dependencies))  # Remove duplicates
    
    def _extract_foreign_keys(self, request_body: Dict, spec: OpenAPISpec) -> List[str]:
        """Extract foreign key references from request body."""
        foreign_keys = []
        
        # Get schema from request body
        content = request_body.get('content', {})
        for media_type, media_obj in content.items():
            schema = media_obj.get('schema', {})
            
            # Handle $ref
            if '$ref' in schema:
                schema_name = schema['$ref'].split('/')[-1]
                schema = spec.components.get('schemas', {}).get(schema_name, {}) if spec.components else {}
            
            # Look for properties that look like foreign keys
            properties = schema.get('properties', {})
            for prop_name, prop_schema in properties.items():
                # Common patterns: ownerId, owner_id, parentId, etc.
                if re.search(r'(Id|_id)$', prop_name):
                    # Extract entity name
                    entity = re.sub(r'(Id|_id)$', '', prop_name)
                    entity = entity.capitalize()
                    foreign_keys.append(entity)
                
                # Check for $ref in property
                if '$ref' in prop_schema:
                    ref_name = prop_schema['$ref'].split('/')[-1]
                    foreign_keys.append(ref_name)
        
        return foreign_keys
    
    def _find_create_endpoint(self, entity_name: str, spec: OpenAPISpec) -> Optional[str]:
        """Find the CREATE endpoint for an entity."""
        # Look for POST endpoints with the entity name in path or tag
        for endpoint in spec.endpoints:
            if endpoint.method != HTTPMethod.POST:
                continue
            
            # Check path
            path_lower = endpoint.path.lower()
            entity_lower = entity_name.lower()
            
            if entity_lower in path_lower or f'/{entity_lower}' in path_lower:
                return endpoint.unique_id
            
            # Check tags
            for tag in endpoint.tags:
                if entity_lower in tag.lower():
                    return endpoint.unique_id
            
            # Check operation ID
            if endpoint.operation_id and entity_lower in endpoint.operation_id.lower():
                return endpoint.unique_id
        
        return None
    
    def _analyze_path_dependencies(self, endpoint: APIEndpoint, spec: OpenAPISpec) -> List[str]:
        """Analyze path for dependencies."""
        dependencies = []
        
        # Extract path segments
        segments = [s for s in endpoint.path.split('/') if s and not s.startswith('{')]
        
        # If path has nested resources, depend on parent resource creation
        # Example: /owners/{ownerId}/pets -> depends on POST /owners
        if len(segments) > 1:
            # Look for parent resource CREATE endpoint
            parent_resource = segments[-2] if len(segments) >= 2 else segments[0]
            create_endpoint = self._find_create_endpoint(parent_resource, spec)
            if create_endpoint and create_endpoint != endpoint.unique_id:
                dependencies.append(create_endpoint)
        
        return dependencies
    
    def _extract_entity_type(self, endpoint: APIEndpoint) -> str:
        """Extract entity type from endpoint."""
        # Try tags first
        if endpoint.tags:
            return endpoint.tags[0].capitalize()
        
        # Extract from path
        segments = [s for s in endpoint.path.split('/') if s and not s.startswith('{')]
        if segments:
            return segments[-1].rstrip('s').capitalize()
        
        return "Unknown"
    
    def _extract_parent_entity(self, endpoint: APIEndpoint, spec: OpenAPISpec) -> Optional[str]:
        """Extract parent entity if exists."""
        segments = [s for s in endpoint.path.split('/') if s and not s.startswith('{')]
        
        if len(segments) > 1:
            return segments[-2].rstrip('s').capitalize()
        
        return None
    
    def get_execution_order(self) -> List[str]:
        """Get execution order based on dependencies (topological sort)."""
        try:
            # Topological sort
            return list(nx.topological_sort(self.dependency_graph))
        except nx.NetworkXError:
            # If there's a cycle, use a best-effort approach
            return self._resolve_with_cycles()
    
    def _resolve_with_cycles(self) -> List[str]:
        """Resolve execution order when cycles exist."""
        # Group by strongly connected components
        sccs = list(nx.strongly_connected_components(self.dependency_graph))
        
        # Create condensed graph
        condensed = nx.condensation(self.dependency_graph, sccs)
        
        # Topological sort on condensed graph
        order = []
        for scc_nodes in nx.topological_sort(condensed):
            # Add all nodes from this SCC
            scc = sccs[scc_nodes]
            order.extend(sorted(scc))  # Sort for consistency
        
        return order
    
    def get_dependency_levels(self) -> Dict[str, int]:
        """Get dependency level for each endpoint (0 = no dependencies)."""
        levels = {}
        
        for node in self.dependency_graph.nodes():
            # Level is the longest path from any root
            try:
                predecessors = nx.ancestors(self.dependency_graph, node)
                levels[node] = len(predecessors)
            except nx.NetworkXError:
                levels[node] = 0
        
        return levels
    
    def visualize_dependencies(self) -> str:
        """Generate a text visualization of dependencies."""
        lines = ["Dependency Graph:", "=" * 50]
        
        levels = self.get_dependency_levels()
        max_level = max(levels.values()) if levels else 0
        
        for level in range(max_level + 1):
            nodes_at_level = [node for node, l in levels.items() if l == level]
            if nodes_at_level:
                lines.append(f"\nLevel {level}:")
                for node in sorted(nodes_at_level):
                    endpoint = self.endpoint_map.get(node)
                    if endpoint:
                        lines.append(f"  - {endpoint.method.value} {endpoint.path}")
                    else:
                        lines.append(f"  - {node}")
        
        return "\n".join(lines)
