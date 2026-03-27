"""Models for test case representation."""

from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field
from enum import Enum
from datetime import datetime


class TestType(str, Enum):
    """Type of test scenario."""
    POSITIVE = "positive"
    NEGATIVE = "negative"
    EDGE_CASE = "edge_case"
    SECURITY = "security"
    PERFORMANCE = "performance"


class Priority(str, Enum):
    """Test priority levels."""
    P0 = "P0"  # Critical - must pass
    P1 = "P1"  # High - should pass
    P2 = "P2"  # Medium - nice to pass
    P3 = "P3"  # Low - optional


class ExecutionGroup(str, Enum):
    """Test execution groups."""
    SMOKE = "smoke"
    REGRESSION = "regression"
    INTEGRATION = "integration"
    E2E = "e2e"
    NIGHTLY = "nightly"


class TestStep(BaseModel):
    """Represents a single test step."""
    keyword: str  # Given, When, Then, And, But
    text: str
    data_table: Optional[List[Dict[str, str]]] = None
    doc_string: Optional[str] = None


class TestScenario(BaseModel):
    """Represents a Cucumber scenario."""
    scenario_id: str = ""  # TC001_S01 format (auto-generated if empty)
    name: str
    description: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    test_type: TestType
    priority: Priority = Priority.P1  # Default to high priority
    execution_group: ExecutionGroup = ExecutionGroup.REGRESSION
    steps: List[TestStep] = Field(default_factory=list)
    examples: Optional[List[Dict[str, Any]]] = None
    endpoint_id: str
    depends_on: List[str] = Field(default_factory=list)
    estimated_duration: float = 0.0  # Estimated duration in seconds
    author: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    modified_at: datetime = Field(default_factory=datetime.now)


class TestCase(BaseModel):
    """Represents a complete test case (Feature)."""
    test_case_id: str = ""  # TC001 format (auto-generated if empty)
    feature_name: str
    description: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    priority: Priority = Priority.P1
    background: Optional[List[TestStep]] = None
    scenarios: List[TestScenario] = Field(default_factory=list)
    endpoint_id: str
    file_path: Optional[str] = None
    author: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    modified_at: datetime = Field(default_factory=datetime.now)


class TestSuite(BaseModel):
    """Represents a collection of test cases."""
    name: str
    description: Optional[str] = None
    test_cases: List[TestCase] = Field(default_factory=list)
    execution_order: List[str] = Field(default_factory=list)  # Ordered endpoint IDs
    created_at: datetime = Field(default_factory=datetime.now)
    
    def get_ordered_test_cases(self) -> List[TestCase]:
        """Get test cases in dependency order."""
        ordered = []
        endpoint_map = {tc.endpoint_id: tc for tc in self.test_cases}
        
        for endpoint_id in self.execution_order:
            if endpoint_id in endpoint_map:
                ordered.append(endpoint_map[endpoint_id])
        
        # Add any remaining test cases not in execution order
        for tc in self.test_cases:
            if tc not in ordered:
                ordered.append(tc)
        
        return ordered
