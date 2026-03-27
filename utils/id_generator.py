"""Utility for generating and managing test case IDs."""

from typing import Dict, List
import hashlib


class TestIDGenerator:
    """Generates unique test case and scenario IDs."""
    
    def __init__(self):
        """Initialize ID generator."""
        self._test_case_counter = 0
        self._scenario_counters: Dict[str, int] = {}
    
    def generate_test_case_id(self, endpoint_id: str = None) -> str:
        """
        Generate unique test case ID.
        
        Args:
            endpoint_id: Optional endpoint ID for context
        
        Returns:
            Test case ID in format TC001, TC002, etc.
        """
        self._test_case_counter += 1
        return f"TC{self._test_case_counter:03d}"
    
    def generate_scenario_id(self, test_case_id: str, scenario_index: int = None) -> str:
        """
        Generate unique scenario ID.
        
        Args:
            test_case_id: Parent test case ID (e.g., TC001)
            scenario_index: Optional index for the scenario
        
        Returns:
            Scenario ID in format TC001_S01, TC001_S02, etc.
        """
        if scenario_index is None:
            # Auto-increment counter for this test case
            if test_case_id not in self._scenario_counters:
                self._scenario_counters[test_case_id] = 0
            self._scenario_counters[test_case_id] += 1
            scenario_index = self._scenario_counters[test_case_id]
        
        return f"{test_case_id}_S{scenario_index:02d}"
    
    def reset(self):
        """Reset all counters."""
        self._test_case_counter = 0
        self._scenario_counters.clear()
    
    def get_current_count(self) -> Dict[str, int]:
        """Get current counter values."""
        return {
            'test_cases': self._test_case_counter,
            'scenarios': sum(self._scenario_counters.values())
        }


class CorrelationIDGenerator:
    """Generates correlation IDs for tracing across agents."""
    
    @staticmethod
    def generate(prefix: str = "REQ") -> str:
        """
        Generate correlation ID.
        
        Args:
            prefix: Prefix for the correlation ID
        
        Returns:
            Correlation ID in format REQ_20240117_abc123
        """
        from datetime import datetime
        import uuid
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_id = uuid.uuid4().hex[:6]
        
        return f"{prefix}_{timestamp}_{unique_id}"
    
    @staticmethod
    def generate_from_context(endpoint_id: str, test_type: str) -> str:
        """
        Generate deterministic correlation ID from context.
        
        Args:
            endpoint_id: Endpoint identifier
            test_type: Test type (positive, negative, etc.)
        
        Returns:
            Correlation ID
        """
        context = f"{endpoint_id}_{test_type}"
        hash_value = hashlib.md5(context.encode()).hexdigest()[:8]
        
        return f"CORR_{hash_value}"
