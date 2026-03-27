"""Models for validation and test results."""

from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field
from enum import Enum
from datetime import datetime


class ValidationStatus(str, Enum):
    """Status of validation."""
    PASSED = "passed"
    FAILED = "failed"
    WARNING = "warning"
    SKIPPED = "skipped"


class ValidationIssue(BaseModel):
    """Represents a validation issue."""
    severity: str  # error, warning, info
    message: str
    location: Optional[str] = None
    expected: Optional[Any] = None
    actual: Optional[Any] = None


class ValidationResult(BaseModel):
    """Result of spec validation."""
    endpoint_id: str
    status: ValidationStatus
    issues: List[ValidationIssue] = Field(default_factory=list)
    checks_performed: Dict[str, bool] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.now)
    
    @property
    def is_valid(self) -> bool:
        """Check if validation passed. WARNING is treated as valid — only FAILED blocks test generation."""
        return self.status in (ValidationStatus.PASSED, ValidationStatus.WARNING)


class TestStatus(str, Enum):
    """Status of test execution."""
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    ERROR = "error"


class TestResult(BaseModel):
    """Result of a single test execution."""
    scenario_name: str
    status: TestStatus
    duration_ms: float = 0.0
    error_message: Optional[str] = None
    stack_trace: Optional[str] = None
    steps_passed: int = 0
    steps_failed: int = 0
    steps_skipped: int = 0
    screenshots: List[str] = Field(default_factory=list)
    logs: List[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=datetime.now)


class ExecutionResult(BaseModel):
    """Result of test suite execution."""
    suite_name: str
    total_tests: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0
    total_duration_ms: float = 0.0
    test_results: List[TestResult] = Field(default_factory=list)
    start_time: datetime = Field(default_factory=datetime.now)
    end_time: Optional[datetime] = None
    
    @property
    def success_rate(self) -> float:
        """Calculate success rate."""
        if self.total_tests == 0:
            return 0.0
        return (self.passed / self.total_tests) * 100


class ReviewFeedback(BaseModel):
    """Feedback from review agents."""
    reviewer: str
    status: str  # approved, needs_changes, rejected
    comments: List[str] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)
    coverage_analysis: Optional[Dict[str, Any]] = None
    timestamp: datetime = Field(default_factory=datetime.now)


class ReportData(BaseModel):
    """Comprehensive report data."""
    project_name: str
    execution_result: ExecutionResult
    validation_results: List[ValidationResult] = Field(default_factory=list)
    review_feedbacks: List[ReviewFeedback] = Field(default_factory=list)
    coverage_summary: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    generated_at: datetime = Field(default_factory=datetime.now)
