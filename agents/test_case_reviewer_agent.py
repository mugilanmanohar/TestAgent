"""Test case reviewer agent for reviewing generated test cases."""

from typing import Dict, Any, List
from agents.base_agent import BaseAgent
from models.test_case_models import TestSuite, TestCase, TestType
from models.result_models import ReviewFeedback
import json


class TestCaseReviewerAgent(BaseAgent):
    """Agent to review test cases for completeness and quality."""
    
    def __init__(self, **kwargs):
        """Initialize test case reviewer agent."""
        super().__init__(
            name="Test Case Reviewer Agent",
            description="Reviews test cases for positive/negative scenarios and edge cases",
            **kwargs
        )
    
    def execute(self, test_suite: TestSuite) -> ReviewFeedback:
        """
        Execute test case review.
        
        Args:
            test_suite: Test suite to review
        
        Returns:
            ReviewFeedback with analysis and suggestions
        """
        self.log_info("Starting test case review...")
        
        comments = []
        suggestions = []
        coverage_analysis = {}
        
        # Analyze test coverage
        total_scenarios = sum(len(tc.scenarios) for tc in test_suite.test_cases)
        positive_count = sum(
            len([s for s in tc.scenarios if s.test_type == TestType.POSITIVE])
            for tc in test_suite.test_cases
        )
        negative_count = sum(
            len([s for s in tc.scenarios if s.test_type == TestType.NEGATIVE])
            for tc in test_suite.test_cases
        )
        edge_case_count = sum(
            len([s for s in tc.scenarios if s.test_type == TestType.EDGE_CASE])
            for tc in test_suite.test_cases
        )
        
        coverage_analysis = {
            'total_test_cases': len(test_suite.test_cases),
            'total_scenarios': total_scenarios,
            'positive_scenarios': positive_count,
            'negative_scenarios': negative_count,
            'edge_case_scenarios': edge_case_count,
            'positive_percentage': (positive_count / total_scenarios * 100) if total_scenarios > 0 else 0,
            'negative_percentage': (negative_count / total_scenarios * 100) if total_scenarios > 0 else 0,
            'edge_case_percentage': (edge_case_count / total_scenarios * 100) if total_scenarios > 0 else 0
        }
        
        # Review each test case  (rule-based — these are the only ones that can block)
        rule_comments: List[str] = []
        rule_suggestions: List[str] = []
        for test_case in test_suite.test_cases:
            case_comments, case_suggestions = self._review_test_case(test_case)
            rule_comments.extend(case_comments)
            rule_suggestions.extend(case_suggestions)

        comments.extend(rule_comments)
        suggestions.extend(rule_suggestions)

        # Use AI review to augment findings (informational only — never blocks)
        self.log_info("Running AI review of test cases...")
        ai_results = self._ai_review(test_suite, coverage_analysis)
        comments.extend(ai_results.get('comments', []))
        suggestions.extend(ai_results.get('suggestions', []))

        # Status is driven ONLY by rule-based issues, not AI suggestions
        critical_rule_issues = [c for c in rule_comments if any(
            kw in c.lower() for kw in ("missing 'when'", "missing 'then'", 'missing positive', 'missing negative')
        )]
        status = 'needs_changes' if critical_rule_issues else 'approved'

        self.log_info(f"Review complete: {status} ({len(comments)} comments, {len(suggestions)} suggestions)")
        
        return ReviewFeedback(
            reviewer=self.name,
            status=status,
            comments=comments,
            suggestions=suggestions,
            coverage_analysis=coverage_analysis
        )
    
    def _review_test_case(self, test_case: TestCase) -> tuple[List[str], List[str]]:
        """Review a single test case."""
        comments = []
        suggestions = []
        
        # Check for scenario diversity
        scenario_types = {s.test_type for s in test_case.scenarios}
        
        if TestType.POSITIVE not in scenario_types:
            comments.append(f"{test_case.feature_name}: Missing positive test scenarios")
            suggestions.append(f"Add at least one positive/happy path scenario for {test_case.feature_name}")
        
        if TestType.NEGATIVE not in scenario_types:
            comments.append(f"{test_case.feature_name}: Missing negative test scenarios")
            suggestions.append(f"Add negative scenarios to test error handling for {test_case.feature_name}")
        
        # Check for edge cases
        if TestType.EDGE_CASE not in scenario_types:
            suggestions.append(f"Consider adding edge case scenarios for {test_case.feature_name}")
        
        # Check scenario quality
        for scenario in test_case.scenarios:
            # A valid scenario needs at minimum a When + Then (Given is optional for some endpoints).
            # Using < 2 avoids false positives on GET endpoints that have no Given step.
            if len(scenario.steps) < 2:
                comments.append(
                    f"{test_case.feature_name} - {scenario.name}: "
                    f"Scenario has only {len(scenario.steps)} step(s), might be incomplete"
                )
            
            # Check for proper Given-When-Then structure
            keywords = [step.keyword for step in scenario.steps]
            if 'When' not in keywords:
                comments.append(f"{scenario.name}: Missing 'When' step")
            if 'Then' not in keywords:
                comments.append(f"{scenario.name}: Missing 'Then' step")
        
        return comments, suggestions
    
    def _ai_review(self, test_suite: TestSuite, coverage_analysis: Dict[str, Any]) -> Dict[str, List[str]]:
        """Use AI to provide additional review insights."""
        system_prompt = """You are an expert QA engineer reviewing API test cases.
        Analyze the test suite and provide insights on:
        1. Test coverage completeness
        2. Missing test scenarios
        3. Quality of test case design
        4. Suggestions for improvement
        
        Provide your response as JSON with 'comments' and 'suggestions' arrays."""
        
        user_prompt = f"""Review this test suite:
        
        Test Cases: {len(test_suite.test_cases)}
        Total Scenarios: {coverage_analysis['total_scenarios']}
        Positive Scenarios: {coverage_analysis['positive_scenarios']} ({coverage_analysis['positive_percentage']:.1f}%)
        Negative Scenarios: {coverage_analysis['negative_scenarios']} ({coverage_analysis['negative_percentage']:.1f}%)
        Edge Cases: {coverage_analysis['edge_case_scenarios']} ({coverage_analysis['edge_case_percentage']:.1f}%)
        
        Sample scenarios from first test case:
        {json.dumps([{'name': s.name, 'type': s.test_type.value, 'steps': len(s.steps)} for s in test_suite.test_cases[0].scenarios[:5]], indent=2) if test_suite.test_cases else '[]'}
        
        Provide analysis and recommendations."""
        
        try:
            response = self.generate_completion(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.7
            )
            
            # Strip markdown code fences if present (```json ... ```)
            cleaned = response.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("```", 2)[1]          # remove opening fence
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]                       # strip "json" language tag
                cleaned = cleaned.rsplit("```", 1)[0].strip()  # remove closing fence

            result = json.loads(cleaned)
            # Normalise: AI sometimes returns nested lists, dicts, or plain strings
            def _flatten(items) -> list:
                out = []
                for item in (items or []):
                    if isinstance(item, str):
                        out.append(item)
                    elif isinstance(item, list):
                        out.extend(_flatten(item))   # recurse into nested lists
                    elif isinstance(item, dict):
                        # {"comment": "..."} or {"text": "..."} → take first value
                        out.append(str(next(iter(item.values()), item)))
                    else:
                        out.append(str(item))
                return out
            return {
                'comments':    _flatten(result.get('comments', [])),
                'suggestions': _flatten(result.get('suggestions', [])),
            }
        except Exception as e:
            self.log_warning(f"AI review failed: {str(e)}")
            return {'comments': [], 'suggestions': []}
