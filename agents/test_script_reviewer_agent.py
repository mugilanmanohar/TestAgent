"""Test script reviewer agent for reviewing generated test scripts."""

from typing import Dict, Any, List
from pathlib import Path
from agents.base_agent import BaseAgent
from models.spec_models import OpenAPISpec
from models.result_models import ReviewFeedback
import ast
import re
import json


class TestScriptReviewerAgent(BaseAgent):
    """Agent to review test scripts against API endpoints."""
    
    def __init__(self, **kwargs):
        """Initialize test script reviewer agent."""
        super().__init__(
            name="Test Script Reviewer Agent",
            description="Reviews test scripts against Swagger API endpoints",
            **kwargs
        )
    
    def execute(
        self,
        generated_scripts: Dict[str, str],
        spec: OpenAPISpec
    ) -> ReviewFeedback:
        """
        Execute test script review.
        
        Args:
            generated_scripts: Dictionary mapping test case name to script path
            spec: OpenAPI specification
        
        Returns:
            ReviewFeedback with analysis
        """
        self.log_info("Starting test script review...")
        
        comments = []
        suggestions = []
        
        endpoint_map = {ep.unique_id: ep for ep in spec.endpoints}
        
        # Review each script
        for test_name, script_path in generated_scripts.items():
            if not Path(script_path).exists():
                comments.append(f"{test_name}: Script file not found at {script_path}")
                continue
            
            script_comments, script_suggestions = self._review_script(
                script_path, spec, endpoint_map
            )
            
            comments.extend([f"{test_name}: {c}" for c in script_comments])
            suggestions.extend([f"{test_name}: {s}" for s in script_suggestions])

        # AI review of scripts
        self.log_info("Running AI review of test scripts...")
        ai_results = self._ai_review_scripts(generated_scripts, spec)
        comments.extend(ai_results.get('comments', []))
        suggestions.extend(ai_results.get('suggestions', []))

        # Determine status: only escalate on hard errors (syntax / missing step defs)
        # Suggestions and style warnings from AI should NOT block execution.
        hard_errors = [c for c in comments if any(
            kw in c.lower() for kw in ('syntax error', 'no step definitions found', 'script file not found')
        )]
        status = 'needs_changes' if hard_errors else 'approved'
        
        self.log_info(f"Script review complete: {status}")
        
        return ReviewFeedback(
            reviewer=self.name,
            status=status,
            comments=comments,
            suggestions=suggestions
        )
    
    def _ai_review_scripts(
        self,
        generated_scripts: Dict[str, str],
        spec: OpenAPISpec
    ) -> Dict[str, List[str]]:
        """Use AI to review the generated test scripts for quality and correctness."""
        system_prompt = """You are an expert Python/pytest QA engineer reviewing auto-generated pytest-bdd test scripts.
Analyze the provided scripts and identify:
1. Missing or incorrect assertions
2. Hardcoded values that should be dynamic
3. Steps that only have 'pass' and are not implemented
4. Incorrect API paths or HTTP methods vs the spec
5. Missing error handling
6. Opportunities for better test coverage

Respond with a JSON object containing:
- "comments": list of specific issues found (be concise, one issue per entry)
- "suggestions": list of actionable improvement recommendations"""

        # Collect script content snippets for review (limit tokens)
        script_summaries = []
        for test_name, script_path in list(generated_scripts.items())[:5]:  # Limit to 5 scripts
            if Path(script_path).exists():
                with open(script_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                # Truncate long scripts
                if len(content) > 1500:
                    content = content[:1500] + "\n... (truncated)"
                script_summaries.append(f"=== {test_name} ===\n{content}")

        if not script_summaries:
            return {'comments': [], 'suggestions': []}

        # Build endpoint summary for context
        endpoints_summary = [
            f"{ep.method.value} {ep.path} (id: {ep.unique_id})"
            for ep in spec.endpoints[:10]
        ]

        user_prompt = f"""Review these pytest-bdd test scripts generated for an API with these endpoints:
{chr(10).join(endpoints_summary)}

Scripts:
{chr(10).join(script_summaries)}

Return your review as JSON with 'comments' and 'suggestions' arrays."""

        try:
            response = self.generate_completion(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.5
            )
            cleaned = response.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("```", 2)[1]
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
                cleaned = cleaned.rsplit("```", 1)[0].strip()

            result = json.loads(cleaned)

            def _flatten(items) -> list:
                out = []
                for item in (items or []):
                    if isinstance(item, str):
                        out.append(item)
                    elif isinstance(item, list):
                        out.extend(_flatten(item))
                    elif isinstance(item, dict):
                        out.append(str(next(iter(item.values()), item)))
                    else:
                        out.append(str(item))
                return out

            return {
                'comments': _flatten(result.get('comments', [])),
                'suggestions': _flatten(result.get('suggestions', [])),
            }
        except Exception as e:
            self.log_warning(f"AI script review failed: {str(e)}")
            return {'comments': [], 'suggestions': []}

    def _review_script(
        self,
        script_path: str,
        spec: OpenAPISpec,
        endpoint_map: Dict[str, Any]
    ) -> tuple[List[str], List[str]]:
        """Review a single test script."""
        comments = []
        suggestions = []
        
        try:
            with open(script_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Parse Python AST
            try:
                tree = ast.parse(content)
            except SyntaxError as e:
                comments.append(f"Syntax error in script: {str(e)}")
                return comments, suggestions
            
            # Check for required imports
            imports = self._extract_imports(tree)
            required_imports = ['pytest', 'requests']
            
            for req in required_imports:
                if req not in imports:
                    suggestions.append(f"Consider importing '{req}' if not already available")
            
            # Check for step definitions
            step_functions = self._extract_step_functions(tree)
            
            if not step_functions:
                comments.append("No step definitions found in script")
            
            # Check for TODO comments
            todo_count = content.count('TODO')
            if todo_count > 0:
                suggestions.append(f"Script contains {todo_count} TODO items that need implementation")
            
            # Check for hardcoded values
            if self._has_hardcoded_values(content):
                suggestions.append("Consider moving hardcoded values to configuration or test data files")
            
            # Check for error handling
            if 'try:' not in content and 'except' not in content:
                suggestions.append("Consider adding error handling for robustness")
            
            # Validate API calls match spec
            api_calls = self._extract_api_calls(content)
            validation_issues = self._validate_api_calls(api_calls, spec)
            comments.extend(validation_issues)
            
        except Exception as e:
            comments.append(f"Failed to review script: {str(e)}")
        
        return comments, suggestions
    
    def _extract_imports(self, tree: ast.AST) -> List[str]:
        """Extract import statements from AST."""
        imports = []
        
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.append(node.module)
        
        return imports
    
    def _extract_step_functions(self, tree: ast.AST) -> List[str]:
        """Extract step definition functions."""
        step_functions = []
        
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                # Check if function has step decorator
                for decorator in node.decorator_list:
                    if isinstance(decorator, ast.Call):
                        if hasattr(decorator.func, 'id'):
                            if decorator.func.id in ['given', 'when', 'then']:
                                step_functions.append(node.name)
                    elif hasattr(decorator, 'id'):
                        if decorator.id in ['given', 'when', 'then']:
                            step_functions.append(node.name)
        
        return step_functions
    
    def _has_hardcoded_values(self, content: str) -> bool:
        """Check for hardcoded URLs, keys, etc."""
        patterns = [
            r'https?://[^\s\'"]+',  # URLs
            r'api[_-]?key\s*=\s*["\'][^"\']+["\']',  # API keys
        ]
        
        for pattern in patterns:
            if re.search(pattern, content, re.IGNORECASE):
                return True
        
        return False
    
    def _extract_api_calls(self, content: str) -> List[Dict[str, str]]:
        """Extract API calls from script."""
        api_calls = []
        
        # Look for requests.get, requests.post, etc.
        patterns = [
            r'requests\.(get|post|put|patch|delete)\s*\(',
            r'api_client\.(get|post|put|patch|delete)\s*\(',
        ]
        
        for pattern in patterns:
            matches = re.finditer(pattern, content, re.IGNORECASE)
            for match in matches:
                api_calls.append({
                    'method': match.group(1).upper(),
                    'context': content[max(0, match.start() - 50):min(len(content), match.end() + 50)]
                })
        
        return api_calls
    
    def _validate_api_calls(
        self,
        api_calls: List[Dict[str, str]],
        spec: OpenAPISpec
    ) -> List[str]:
        """Validate API calls against spec."""
        issues = []
        
        # Extract available methods from spec
        spec_methods = {ep.method.value for ep in spec.endpoints}
        
        for call in api_calls:
            if call['method'] not in spec_methods:
                issues.append(
                    f"API call uses method '{call['method']}' which is not in the spec"
                )
        
        return issues
