"""Data models for the test automation agent system."""

from .spec_models import (
    APIEndpoint,
    APIParameter,
    APIResponse,
    OpenAPISpec,
    EndpointDependency
)
from .test_case_models import (
    TestCase,
    TestScenario,
    TestStep,
    TestSuite
)
from .result_models import (
    ValidationResult,
    TestResult,
    ExecutionResult,
    ReportData
)

__all__ = [
    'APIEndpoint',
    'APIParameter',
    'APIResponse',
    'OpenAPISpec',
    'EndpointDependency',
    'TestCase',
    'TestScenario',
    'TestStep',
    'TestSuite',
    'ValidationResult',
    'TestResult',
    'ExecutionResult',
    'ReportData'
]
