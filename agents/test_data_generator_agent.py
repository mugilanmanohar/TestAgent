"""Test data generator agent for automatic test data generation from OpenAPI schemas."""

import json
import os
import random
import string
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

# Absolute project root — safe regardless of working directory
_PROJECT_ROOT = Path(__file__).parent.parent
from enum import Enum
from agents.base_agent import BaseAgent
from models.spec_models import OpenAPISpec


class DataType(Enum):
    """Data generation types."""
    VALID = "valid"
    INVALID = "invalid"
    EDGE_CASE = "edge_case"
    BOUNDARY = "boundary"


class TestDataGeneratorAgent(BaseAgent):
    """
    Agent that automatically generates test data from OpenAPI schemas.
    No manual factories needed - intelligently reads spec and generates appropriate data.
    """
    
    def __init__(self, **kwargs):
        """Initialize test data generator agent."""
        super().__init__(
            name="Test Data Generator Agent",
            description="Automatically generates test data from OpenAPI schemas",
            agent_key="test_data_generator_agent",
            **kwargs
        )
        self.spec = None
        self.schemas = {}
        self._generated_resources = {}  # Track generated resources for dependencies
    
    def execute(self, spec: OpenAPISpec, testdata_dir: str = None) -> Dict[str, Any]:
        """
        Execute test data generation from OpenAPI spec.

        Args:
            spec: Parsed OpenAPI specification
            testdata_dir: Directory to write per-scenario JSON test data files

        Returns:
            Dictionary containing generated test data for all schemas
        """
        self.log_info("Starting test data generation from OpenAPI spec...")

        self.spec = spec
        self.schemas = self._extract_schemas(spec)

        test_data = {
            'schemas': {},
            'valid_data': {},
            'invalid_data': {},
            'edge_cases': {},
            'dependencies': {}
        }

        # Generate data for each schema
        for schema_name in self.schemas.keys():
            self.log_info(f"Generating test data for schema: {schema_name}")

            # Try LLM-driven generation first, fall back to rule-based
            llm_data = self._llm_generate_test_data(schema_name)
            if llm_data:
                test_data['valid_data'][schema_name] = llm_data.get('valid', [self.generate(schema_name, DataType.VALID)])
                test_data['invalid_data'][schema_name] = llm_data.get('invalid', self._generate_invalid_variations(schema_name))
                test_data['edge_cases'][schema_name] = llm_data.get('edge_cases', self.generate_edge_cases(schema_name))
            else:
                test_data['valid_data'][schema_name] = [
                    self.generate(schema_name, DataType.VALID) for _ in range(3)
                ]
                test_data['invalid_data'][schema_name] = self._generate_invalid_variations(schema_name)
                test_data['edge_cases'][schema_name] = self.generate_edge_cases(schema_name)

        test_data['dependencies'] = self._detect_dependencies()

        # ── Write JSON files to testdata/ ──────────────────────────────────────
        if testdata_dir is None:
            testdata_dir = str(_PROJECT_ROOT / "generated" / "testdata")
        out_dir = Path(testdata_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        for schema_name in self.schemas.keys():
            # valid — first variation only (most useful for tests)
            valid_path = out_dir / f"{schema_name}_valid.json"
            with open(valid_path, 'w', encoding='utf-8') as f:
                json.dump(test_data['valid_data'][schema_name][0], f, indent=2, default=str)

            # invalid — first variation
            if test_data['invalid_data'][schema_name]:
                invalid_path = out_dir / f"{schema_name}_invalid.json"
                with open(invalid_path, 'w', encoding='utf-8') as f:
                    json.dump(test_data['invalid_data'][schema_name][0].get('data', {}), f, indent=2, default=str)

            # edge case — first variation
            if test_data['edge_cases'][schema_name]:
                edge_path = out_dir / f"{schema_name}_edge_case.json"
                with open(edge_path, 'w', encoding='utf-8') as f:
                    json.dump(test_data['edge_cases'][schema_name][0], f, indent=2, default=str)

        self.log_info(f"Generated test data for {len(self.schemas)} schemas → {out_dir}/")

        return test_data
    
    def generate(
        self, 
        schema_name: str, 
        data_type: DataType = DataType.VALID,
        overrides: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Generate test data for a specific schema.
        
        Args:
            schema_name: Name of the schema (e.g., "Pet", "User")
            data_type: Type of data to generate
            overrides: Manual overrides for specific fields
        
        Returns:
            Generated test data dictionary
        """
        if schema_name not in self.schemas:
            self.log_warning(f"Schema '{schema_name}' not found")
            return {}
        
        schema = self.schemas[schema_name]
        data = {}
        
        properties = schema.get('properties', {})
        required = schema.get('required', [])
        
        # Generate data for each property
        for prop_name, prop_schema in properties.items():
            if data_type == DataType.VALID:
                data[prop_name] = self._generate_valid_value(prop_name, prop_schema, schema_name)
            elif data_type == DataType.INVALID:
                data[prop_name] = self._generate_invalid_value(prop_name, prop_schema)
            elif data_type == DataType.EDGE_CASE:
                data[prop_name] = self._generate_edge_case_value(prop_name, prop_schema)
        
        # Apply overrides
        if overrides:
            data.update(overrides)
        
        return data
    
    def generate_edge_cases(self, schema_name: str) -> List[Dict[str, Any]]:
        """
        Generate multiple edge case variations for a schema.
        
        Args:
            schema_name: Name of the schema
        
        Returns:
            List of edge case data dictionaries
        """
        edge_cases = []
        schema = self.schemas.get(schema_name, {})
        properties = schema.get('properties', {})
        
        for prop_name, prop_schema in properties.items():
            prop_type = prop_schema.get('type', 'string')
            
            # Skip non-edge-case types
            if prop_type in ['boolean', 'object']:
                continue
            
            # Minimum boundary
            edge_min = self.generate(schema_name, DataType.VALID)
            edge_min[prop_name] = self._generate_boundary_value(prop_name, prop_schema, boundary='min')
            edge_cases.append(edge_min)
            
            # Maximum boundary
            edge_max = self.generate(schema_name, DataType.VALID)
            edge_max[prop_name] = self._generate_boundary_value(prop_name, prop_schema, boundary='max')
            edge_cases.append(edge_max)
        
        return edge_cases
    
    def _generate_invalid_variations(self, schema_name: str) -> List[Dict[str, Any]]:
        """Generate multiple invalid data variations for negative testing."""
        invalid_data = []
        schema = self.schemas.get(schema_name, {})
        properties = schema.get('properties', {})
        required = schema.get('required', [])
        
        # Missing required fields
        for req_field in required:
            data = self.generate(schema_name, DataType.VALID)
            del data[req_field]
            invalid_data.append({
                'data': data,
                'missing_field': req_field,
                'expected_error': 'field_required'
            })
        
        # Invalid types
        for prop_name, prop_schema in properties.items():
            data = self.generate(schema_name, DataType.VALID)
            data[prop_name] = self._generate_invalid_value(prop_name, prop_schema)
            invalid_data.append({
                'data': data,
                'invalid_field': prop_name,
                'expected_error': 'type_error'
            })
        
        # Invalid formats (email, url, etc.)
        for prop_name, prop_schema in properties.items():
            if 'format' in prop_schema:
                data = self.generate(schema_name, DataType.VALID)
                data[prop_name] = "invalid_format_value"
                invalid_data.append({
                    'data': data,
                    'invalid_field': prop_name,
                    'expected_error': 'format_error'
                })
        
        return invalid_data
    
    def _llm_generate_test_data(self, schema_name: str) -> Optional[Dict[str, Any]]:
        """Use AI to generate semantically meaningful test data for a schema.

        Returns a dict with keys 'valid' (list), 'invalid' (list), 'edge_cases' (list),
        or None to signal that the caller should fall back to rule-based generation.
        """
        schema = self.schemas.get(schema_name, {})
        if not schema:
            return None

        system_prompt = """You are an expert API test data engineer.
Generate realistic test data for API testing based on JSON Schema definitions.

Return a JSON object with three keys:
- "valid": list of 3 valid data objects (all required fields present, correct types and formats)
- "invalid": list of 3 invalid data objects, each wrapped as {"data": {...}, "invalid_field": "...", "expected_error": "..."}
- "edge_cases": list of 3 edge-case data objects (boundary values, max-length strings, etc.)

CRITICAL rules for "invalid" items — the server MUST return 400 or 422:
1. First invalid: omit ALL required fields (send only 1-2 optional fields)
2. Second invalid: use wrong types (integer where string required, boolean where number required)
3. Third invalid: omit exactly ONE required field (the most critical one, e.g. primary key field)
Do NOT use format violations (bad email, bad URL) — most servers accept those.
Only use missing fields and wrong types, which ALWAYS cause server-side validation errors.

Rules for "valid" items:
- Use realistic data (real-looking names, valid emails, proper phone numbers)
- Vary the 3 samples (different names, cities, etc.)

Rules for "edge_cases":
- Empty strings for optional string fields
- Maximum-length strings for constrained fields
- Minimum/maximum numeric values

Respond with ONLY the JSON object, no explanation."""

        user_prompt = f"""Generate test data for schema '{schema_name}':

Schema definition:
{json.dumps(schema, indent=2)}

Return ONLY the JSON object with 'valid', 'invalid', and 'edge_cases' arrays."""

        try:
            response = self.generate_completion(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.7
            )

            cleaned = response.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("```", 2)[1]
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
                cleaned = cleaned.rsplit("```", 1)[0].strip()

            result = json.loads(cleaned)

            # Normalise: ensure each key exists and is a list
            valid = result.get('valid', [])
            invalid = result.get('invalid', [])
            edge_cases = result.get('edge_cases', [])

            if not isinstance(valid, list) or not valid:
                raise ValueError("LLM returned empty/invalid 'valid' list")

            # Wrap invalid items if they're plain dicts (not wrapped)
            normalised_invalid = []
            for item in invalid:
                if isinstance(item, dict) and 'data' not in item:
                    normalised_invalid.append({'data': item, 'invalid_field': 'unknown', 'expected_error': 'validation_error'})
                else:
                    normalised_invalid.append(item)

            self.log_info(f"LLM generated test data for {schema_name}: {len(valid)} valid, {len(normalised_invalid)} invalid, {len(edge_cases)} edge cases")
            return {
                'valid': valid,
                'invalid': normalised_invalid,
                'edge_cases': edge_cases,
            }

        except Exception as e:
            self.log_warning(f"LLM test data generation failed for {schema_name}: {e} — using rule-based fallback")
            return None

    def _generate_valid_value(self, field_name: str, schema: Dict[str, Any], parent_schema: str = None) -> Any:
        """Generate valid value based on schema type and format."""
        field_type = schema.get('type', 'string')
        field_format = schema.get('format')
        
        # String types
        if field_type == 'string':
            return self._generate_string(field_name, schema, field_format)
        
        # Integer types
        elif field_type == 'integer':
            return self._generate_integer(schema)
        
        # Number types
        elif field_type == 'number':
            return self._generate_number(schema)
        
        # Boolean types
        elif field_type == 'boolean':
            return random.choice([True, False])
        
        # Array types
        elif field_type == 'array':
            item_schema = schema.get('items', {})
            min_items = schema.get('minItems', 1)
            max_items = schema.get('maxItems', 3)
            count = random.randint(min_items, max_items)
            return [self._generate_valid_value(f"{field_name}_item", item_schema, parent_schema) for _ in range(count)]
        
        # Object types
        elif field_type == 'object':
            if schema.get('properties'):
                nested_data = {}
                for prop, prop_schema in schema['properties'].items():
                    nested_data[prop] = self._generate_valid_value(prop, prop_schema, parent_schema)
                return nested_data
            return {}
        
        # Default
        return f"test_{field_name}"
    
    def _generate_string(self, field_name: str, schema: Dict[str, Any], format_type: Optional[str]) -> str:
        """Generate string based on format and constraints."""
        min_length = schema.get('minLength', 1)
        max_length = schema.get('maxLength', 50)
        enum = schema.get('enum')
        
        # Handle enum
        if enum:
            return random.choice(enum)
        
        # Handle specific formats
        if format_type == 'email':
            username = ''.join(random.choices(string.ascii_lowercase, k=8))
            return f"{username}@example.com"
        
        elif format_type == 'uri' or format_type == 'url':
            return f"https://example.com/{field_name}"
        
        elif format_type == 'date':
            return datetime.now().strftime('%Y-%m-%d')
        
        elif format_type == 'date-time':
            return datetime.now().isoformat()
        
        elif format_type == 'uuid':
            return str(uuid.uuid4())
        
        elif format_type == 'hostname':
            return f"{field_name}.example.com"
        
        elif format_type == 'ipv4':
            return f"{random.randint(1, 255)}.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}"
        
        # Check for foreign key patterns (e.g., ownerId, userId)
        if field_name.endswith('Id'):
            parent_name = field_name[:-2]  # Remove 'Id'
            # Check if we have a generated resource for this
            if parent_name.capitalize() in self._generated_resources:
                return self._generated_resources[parent_name.capitalize()]
            # Generate a UUID for foreign key
            resource_id = str(uuid.uuid4())
            self._generated_resources[parent_name.capitalize()] = resource_id
            return resource_id
        
        # Generate random string within constraints
        length = random.randint(min_length, min(max_length, 20))
        
        # Pattern-aware generation
        pattern = schema.get('pattern', '')
        if pattern == r'^\d{5}(-\d{4})?$' or 'zip' in field_name.lower():
            return ''.join(random.choices(string.digits, k=5))

        # Make it readable based on field name semantics
        if 'phone' in field_name.lower() or 'mobile' in field_name.lower():
            # minLength:10, digits only accepted by most APIs
            return ''.join(random.choices(string.digits, k=max(10, min_length)))
        elif 'name' in field_name.lower():
            return f"Test {field_name.replace('_', ' ').title()}"
        elif 'description' in field_name.lower():
            return f"This is a test {field_name}"
        elif 'address' in field_name.lower():
            return f"{random.randint(1, 999)} Main St"
        elif 'city' in field_name.lower():
            return "Austin"
        elif 'state' in field_name.lower() and max_length <= 2:
            return "TX"
        elif 'state' in field_name.lower():
            return "Texas"
        else:
            return ''.join(random.choices(string.ascii_letters, k=length))
    
    def _generate_integer(self, schema: Dict[str, Any]) -> int:
        """Generate integer based on constraints."""
        minimum = schema.get('minimum', 0)
        maximum = schema.get('maximum', 1000)
        
        # Handle exclusive bounds
        if schema.get('exclusiveMinimum'):
            minimum += 1
        if schema.get('exclusiveMaximum'):
            maximum -= 1
        
        return random.randint(minimum, maximum)
    
    def _generate_number(self, schema: Dict[str, Any]) -> float:
        """Generate number based on constraints."""
        minimum = schema.get('minimum', 0.0)
        maximum = schema.get('maximum', 1000.0)
        
        return round(random.uniform(minimum, maximum), 2)
    
    def _generate_invalid_value(self, field_name: str, schema: Dict[str, Any]) -> Any:
        """Generate invalid value for negative testing."""
        field_type = schema.get('type', 'string')
        
        # Type mismatches
        type_invalids = {
            'string': 12345,  # Number instead of string
            'integer': "not_a_number",
            'number': "not_a_number",
            'boolean': "not_a_boolean",
            'array': "not_an_array",
            'object': "not_an_object"
        }
        
        return type_invalids.get(field_type, None)
    
    def _generate_edge_case_value(self, field_name: str, schema: Dict[str, Any]) -> Any:
        """Generate edge case value."""
        return self._generate_boundary_value(field_name, schema, boundary=random.choice(['min', 'max']))
    
    def _generate_boundary_value(self, field_name: str, schema: Dict[str, Any], boundary: str = 'min') -> Any:
        """Generate boundary value (min or max)."""
        field_type = schema.get('type', 'string')
        
        if field_type == 'string':
            min_length = schema.get('minLength', 0)
            max_length = schema.get('maxLength', 255)
            
            if boundary == 'min':
                return 'x' * min_length if min_length > 0 else ''
            else:
                return 'x' * max_length
        
        elif field_type == 'integer':
            minimum = schema.get('minimum', 0)
            maximum = schema.get('maximum', 1000)
            
            return minimum if boundary == 'min' else maximum
        
        elif field_type == 'number':
            minimum = schema.get('minimum', 0.0)
            maximum = schema.get('maximum', 1000.0)
            
            return float(minimum) if boundary == 'min' else float(maximum)
        
        elif field_type == 'array':
            min_items = schema.get('minItems', 0)
            max_items = schema.get('maxItems', 10)
            item_schema = schema.get('items', {})
            
            count = min_items if boundary == 'min' else max_items
            return [self._generate_valid_value(f"{field_name}_item", item_schema) for _ in range(count)]
        
        return self._generate_valid_value(field_name, schema)
    
    def _extract_schemas(self, spec: OpenAPISpec) -> Dict[str, Dict]:
        """Extract schemas from OpenAPI spec."""
        schemas = {}

        # spec.components is a plain dict: {"schemas": {...}, "securitySchemes": {...}, ...}
        if spec.components and isinstance(spec.components, dict):
            schemas = spec.components.get('schemas', {})

        self.log_info(f"Extracted {len(schemas)} schemas from spec")
        return schemas
    
    def _detect_dependencies(self) -> Dict[str, List[str]]:
        """Detect dependencies between schemas based on foreign key patterns."""
        dependencies = {}
        
        for schema_name, schema in self.schemas.items():
            deps = []
            properties = schema.get('properties', {})
            
            for prop_name, prop_schema in properties.items():
                # Check for foreign key pattern (e.g., ownerId, userId)
                if prop_name.endswith('Id'):
                    parent_name = prop_name[:-2].capitalize()
                    if parent_name in self.schemas:
                        deps.append(parent_name)
            
            if deps:
                dependencies[schema_name] = deps
        
        return dependencies
