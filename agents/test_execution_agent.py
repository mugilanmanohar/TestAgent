"""Test execution and report generation agent."""

from typing import Dict, Any, List, Optional
from pathlib import Path
import subprocess
import sys
import json
from datetime import datetime
from agents.base_agent import BaseAgent
from models.test_case_models import TestSuite

# Absolute project root — safe regardless of working directory
_PROJECT_ROOT = Path(__file__).parent.parent
from models.result_models import (
    ExecutionResult, TestResult, TestStatus, ReportData
)
from utils.report_generator import ReportGenerator


class TestExecutionAgent(BaseAgent):
    """Agent to execute tests and generate reports."""
    
    def __init__(self, **kwargs):
        """Initialize test execution agent."""
        super().__init__(
            name="Test Execution Agent",
            description="Executes tests in dependency order and generates reports",
            **kwargs
        )
        self.report_generator = ReportGenerator()
    
    def execute(
        self,
        test_suite: TestSuite,
        test_scripts_dir: str,
        project_name: str = "API Test Suite",
        parallel: bool = False,
        reports_dir: str = None
    ) -> ReportData:
        """
        Execute test suite and generate reports.
        
        Args:
            test_suite: Test suite to execute
            test_scripts_dir: Directory containing test scripts
            project_name: Project name for reports
            parallel: Whether to run tests in parallel
            reports_dir: Directory to save reports
        
        Returns:
            ReportData with execution results
        """
        self.log_info("Starting test execution...")
        
        start_time = datetime.now()
        
        # Run tests
        execution_result = self._run_tests(
            test_suite,
            test_scripts_dir,
            parallel
        )
        
        execution_result.start_time = start_time
        execution_result.end_time = datetime.now()
        execution_result.total_duration_ms = (
            (execution_result.end_time - execution_result.start_time).total_seconds() * 1000
        )
        
        # Default to absolute path under project root
        if reports_dir is None:
            reports_dir = str(_PROJECT_ROOT / "generated" / "reports")

        # Generate reports
        report_data = ReportData(
            project_name=project_name,
            execution_result=execution_result,
            metadata={
                'test_suite_name': test_suite.name,
                'total_test_cases': len(test_suite.test_cases),
                'execution_order': test_suite.execution_order
            }
        )
        
        self.report_generator.output_dir = Path(reports_dir)
        self.report_generator.output_dir.mkdir(parents=True, exist_ok=True)
        generated_reports = self.report_generator.generate_all_reports(report_data)
        
        self.log_info(f"Test execution complete. Reports generated: {', '.join(generated_reports.keys())}")
        
        return report_data
    
    def _run_tests(
        self,
        test_suite: TestSuite,
        test_scripts_dir: str,
        parallel: bool
    ) -> ExecutionResult:
        """Run all tests in the suite."""
        execution_result = ExecutionResult(
            suite_name=test_suite.name,
            total_tests=sum(len(tc.scenarios) for tc in test_suite.test_cases)
        )
        
        scripts_path = Path(test_scripts_dir)
        
        if not scripts_path.exists():
            self.log_error(f"Test scripts directory not found: {test_scripts_dir}")
            return execution_result
        
        # Get test cases in dependency order
        ordered_test_cases = test_suite.get_ordered_test_cases()
        
        # Run tests
        for test_case in ordered_test_cases:
            self.log_info(f"Executing: {test_case.feature_name}")
            
            # Find corresponding test script
            script_name = self._find_test_script(test_case, scripts_path)
            if not script_name:
                self.log_warning(f"No test script found for {test_case.feature_name}")
                continue
            
            # Run test script
            test_results = self._run_test_script(script_name, scripts_path)
            
            # Add to execution result
            for result in test_results:
                execution_result.test_results.append(result)
                
                if result.status == TestStatus.PASSED:
                    execution_result.passed += 1
                elif result.status == TestStatus.FAILED:
                    execution_result.failed += 1
                elif result.status == TestStatus.SKIPPED:
                    execution_result.skipped += 1
                elif result.status == TestStatus.ERROR:
                    execution_result.errors += 1
        
        return execution_result
    
    def _find_test_script(self, test_case, scripts_path: Path) -> Optional[str]:
        """Find test script file for test case."""
        # Try different naming patterns
        patterns = [
            f"test_{self._sanitize_filename(test_case.feature_name)}.py",
            f"{self._sanitize_filename(test_case.feature_name)}.py",
            f"test_{self._sanitize_filename(test_case.endpoint_id)}.py"
        ]
        
        for pattern in patterns:
            script_file = scripts_path / pattern
            if script_file.exists():
                return script_file.name
        
        return None
    
    def _run_test_script(
        self,
        script_name: str,
        scripts_path: Path
    ) -> List[TestResult]:
        """Run a single test script using pytest."""
        results = []
        
        try:
            # Run from the project root (agents/ -> parent = project root)
            # so 'utils/', 'models/', and './generated/...' paths resolve correctly.
            project_root = Path(__file__).parent.parent
            report_file = scripts_path / 'test_report.json'

            # Use sys.executable so we always run the venv's pytest, not the system one
            cmd = [
                sys.executable, '-m', 'pytest',
                str(scripts_path / script_name),
                '-v',
                '--tb=short',
                '--json-report',
                f'--json-report-file={report_file}'
            ]
            
            self.log_info(f"Running: {' '.join(cmd)}")
            
            process = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=str(project_root)
            )
            
            # Parse results from JSON report
            if report_file.exists():
                with open(report_file, 'r') as f:
                    report_data = json.load(f)
                
                # Extract test results
                for test in report_data.get('tests', []):
                    result = self._parse_test_result(test)
                    results.append(result)
                
                # Surface collection errors (exit code 2 = collection error)
                if process.returncode == 2 and not results:
                    # Grab the error message from collectors section if present
                    collectors = report_data.get('collectors', [])
                    error_msgs = []
                    for c in collectors:
                        if c.get('outcome') == 'error':
                            longrepr = c.get('longrepr', '')
                            if longrepr:
                                error_msgs.append(str(longrepr))
                    if not error_msgs:
                        # Fall back to stderr
                        error_msgs.append(process.stderr or process.stdout or "Collection error")
                    results.append(TestResult(
                        scenario_name=script_name,
                        status=TestStatus.ERROR,
                        error_message="Collection error: " + "; ".join(error_msgs)
                    ))
                
                # Clean up report file
                report_file.unlink()
            else:
                # Fallback: parse stdout
                results = self._parse_pytest_output(process.stdout)
                # If still empty and non-zero exit, record as error
                if not results and process.returncode != 0:
                    results.append(TestResult(
                        scenario_name=script_name,
                        status=TestStatus.ERROR,
                        error_message=(process.stderr or process.stdout or "Unknown error")[:500]
                    ))
            
        except FileNotFoundError:
            self.log_error("pytest not found. Please install: pip install pytest pytest-json-report")
            # Create a failed result
            results.append(TestResult(
                scenario_name=script_name,
                status=TestStatus.ERROR,
                error_message="pytest not installed"
            ))
        except Exception as e:
            self.log_error(f"Failed to run test script: {str(e)}")
            results.append(TestResult(
                scenario_name=script_name,
                status=TestStatus.ERROR,
                error_message=str(e)
            ))
        
        return results
    
    def _parse_test_result(self, test_data: Dict[str, Any]) -> TestResult:
        """Parse test result from pytest JSON report."""
        outcome = test_data.get('outcome', 'failed')
        
        status_map = {
            'passed': TestStatus.PASSED,
            'failed': TestStatus.FAILED,
            'skipped': TestStatus.SKIPPED,
            'error': TestStatus.ERROR
        }

        # Extract the failure/error reason from call or setup phase
        error_message = None
        if outcome in ('failed', 'error'):
            for phase in ('call', 'setup', 'teardown'):
                longrepr = test_data.get(phase, {}).get('longrepr')
                if longrepr:
                    if isinstance(longrepr, str):
                        # Keep only the last meaningful assertion line to keep it short
                        lines = [l.strip() for l in longrepr.splitlines() if l.strip()]
                        # Prefer the AssertionError / Exception line
                        for line in reversed(lines):
                            if line.startswith(('AssertionError', 'assert ', 'E ', 'Exception', 'Error')):
                                error_message = line.lstrip('E').strip()
                                break
                        if not error_message and lines:
                            error_message = lines[-1]
                    elif isinstance(longrepr, dict):
                        # pytest-json-report sometimes gives {"reprcrash": {"message": "..."}}
                        reprcrash = longrepr.get('reprcrash', {})
                        error_message = reprcrash.get('message') or str(longrepr)
                    if error_message:
                        break

        return TestResult(
            scenario_name=test_data.get('nodeid', 'Unknown'),
            status=status_map.get(outcome, TestStatus.ERROR),
            duration_ms=test_data.get('duration', 0) * 1000,
            error_message=error_message,
            steps_passed=1 if outcome == 'passed' else 0,
            steps_failed=1 if outcome == 'failed' else 0,
            steps_skipped=1 if outcome == 'skipped' else 0
        )
    
    def _parse_pytest_output(self, output: str) -> List[TestResult]:
        """Parse pytest stdout output (fallback)."""
        results = []
        
        # Simple parsing of pytest output
        lines = output.split('\n')
        
        for line in lines:
            if '::test_' in line:
                if 'PASSED' in line:
                    status = TestStatus.PASSED
                elif 'FAILED' in line:
                    status = TestStatus.FAILED
                elif 'SKIPPED' in line:
                    status = TestStatus.SKIPPED
                else:
                    continue
                
                # Extract test name
                test_name = line.split('::')[1].split()[0]
                
                results.append(TestResult(
                    scenario_name=test_name,
                    status=status,
                    steps_passed=1 if status == TestStatus.PASSED else 0,
                    steps_failed=1 if status == TestStatus.FAILED else 0,
                    steps_skipped=1 if status == TestStatus.SKIPPED else 0
                ))
        
        return results
    
    def _sanitize_filename(self, name: str) -> str:
        """Sanitize string for use as filename."""
        import re
        name = re.sub(r'[<>:"/\\|?*]', '_', name)
        name = name.replace(' ', '_')
        return name.lower()
