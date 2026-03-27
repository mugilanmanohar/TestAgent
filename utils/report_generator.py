"""Report generator for test results."""

import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime
from jinja2 import Template
from models.result_models import ReportData, ExecutionResult, TestResult, TestStatus
import logging

logger = logging.getLogger(__name__)

# Absolute project root — safe regardless of working directory
_PROJECT_ROOT = Path(__file__).parent.parent


class ReportGenerator:
    """Generate test reports in various formats."""
    
    def __init__(self, output_dir: str = None):
        """Initialize report generator."""
        if output_dir is None:
            output_dir = str(_PROJECT_ROOT / "generated" / "reports")
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def generate_json_report(self, report_data: ReportData, filename: str = "report.json") -> str:
        """Generate JSON report."""
        output_path = self.output_dir / filename
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(report_data.model_dump(), f, indent=2, default=str)
        
        logger.info(f"JSON report generated: {output_path}")
        return str(output_path)
    
    def generate_html_report(self, report_data: ReportData, filename: str = "report.html") -> str:
        """Generate HTML report."""
        output_path = self.output_dir / filename
        
        html_content = self._render_html_template(report_data)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        logger.info(f"HTML report generated: {output_path}")
        return str(output_path)
    
    def generate_markdown_report(self, report_data: ReportData, filename: str = "report.md") -> str:
        """Generate Markdown report."""
        output_path = self.output_dir / filename
        
        md_content = self._render_markdown(report_data)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(md_content)
        
        logger.info(f"Markdown report generated: {output_path}")
        return str(output_path)
    
    def _render_html_template(self, report_data: ReportData) -> str:
        """Render HTML template."""
        template = Template('''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Test Report - {{ report_data.project_name }}</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #f5f5f5; padding: 20px; }
        .container { max-width: 1200px; margin: 0 auto; background: white; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        header { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; border-radius: 8px 8px 0 0; }
        h1 { font-size: 28px; margin-bottom: 10px; }
        .metadata { opacity: 0.9; font-size: 14px; }
        .summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; padding: 30px; }
        .stat-card { background: #f8f9fa; padding: 20px; border-radius: 8px; border-left: 4px solid #667eea; }
        .stat-card h3 { color: #666; font-size: 14px; margin-bottom: 10px; text-transform: uppercase; }
        .stat-card .value { font-size: 32px; font-weight: bold; color: #333; }
        .stat-card.passed { border-left-color: #10b981; }
        .stat-card.passed .value { color: #10b981; }
        .stat-card.failed { border-left-color: #ef4444; }
        .stat-card.failed .value { color: #ef4444; }
        .stat-card.skipped { border-left-color: #f59e0b; }
        .stat-card.skipped .value { color: #f59e0b; }
        .stat-card.errors { border-left-color: #f97316; }
        .stat-card.errors .value { color: #f97316; }
        .section { padding: 30px; border-top: 1px solid #e5e7eb; }
        .section h2 { font-size: 20px; margin-bottom: 20px; color: #333; }
        table { width: 100%; border-collapse: collapse; }
        th, td { padding: 12px; text-align: left; border-bottom: 1px solid #e5e7eb; }
        th { background: #f8f9fa; font-weight: 600; color: #666; font-size: 14px; }
        .status { display: inline-block; padding: 4px 12px; border-radius: 12px; font-size: 12px; font-weight: 600; }
        .status.passed { background: #d1fae5; color: #065f46; }
        .status.failed { background: #fee2e2; color: #991b1b; }
        .status.skipped { background: #fef3c7; color: #92400e; }
        .status.error { background: #fecaca; color: #7f1d1d; }
        .progress-bar { width: 100%; height: 8px; background: #e5e7eb; border-radius: 4px; overflow: hidden; }
        .progress-fill { height: 100%; background: #10b981; transition: width 0.3s; }
        .reason { font-size: 12px; color: #b91c1c; background: #fef2f2; border-left: 3px solid #ef4444; padding: 6px 10px; border-radius: 4px; margin-top: 4px; white-space: pre-wrap; word-break: break-word; max-width: 520px; }
        .reason.error { border-left-color: #f97316; color: #9a3412; background: #fff7ed; }
        details summary { cursor: pointer; font-size: 12px; color: #6b7280; }
        details summary:hover { color: #374151; }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>Test Automation Report</h1>
            <div class="metadata">
                <div>Project: {{ report_data.project_name }}</div>
                <div>Generated: {{ report_data.generated_at.strftime('%Y-%m-%d %H:%M:%S') }}</div>
                <div>Duration: {{ "%.2f"|format(report_data.execution_result.total_duration_ms / 1000) }}s</div>
            </div>
        </header>
        
        <div class="summary">
            <div class="stat-card">
                <h3>Total Tests</h3>
                <div class="value">{{ report_data.execution_result.total_tests }}</div>
            </div>
            <div class="stat-card passed">
                <h3>Passed</h3>
                <div class="value">{{ report_data.execution_result.passed }}</div>
            </div>
            <div class="stat-card failed">
                <h3>Failed</h3>
                <div class="value">{{ report_data.execution_result.failed }}</div>
            </div>
            <div class="stat-card skipped">
                <h3>Skipped</h3>
                <div class="value">{{ report_data.execution_result.skipped }}</div>
            </div>
            <div class="stat-card errors">
                <h3>Errors</h3>
                <div class="value">{{ report_data.execution_result.errors }}</div>
            </div>
        </div>
        
        <div class="section">
            <h2>Success Rate</h2>
            <div class="progress-bar">
                <div class="progress-fill" style="width: {{ report_data.execution_result.success_rate }}%"></div>
            </div>
            <p style="margin-top: 10px; color: #666;">{{ "%.1f"|format(report_data.execution_result.success_rate) }}%</p>
        </div>
        
        <div class="section">
            <h2>Test Results</h2>
            <table>
                <thead>
                    <tr>
                        <th>Test Name</th>
                        <th>Status</th>
                        <th>Duration</th>
                        <th>Steps</th>
                        <th>Failure Reason</th>
                    </tr>
                </thead>
                <tbody>
                    {% for test in report_data.execution_result.test_results %}
                    <tr>
                        <td>{{ test.scenario_name }}</td>
                        <td><span class="status {{ test.status.value }}">{{ test.status.value.upper() }}</span></td>
                        <td>{{ "%.2f"|format(test.duration_ms / 1000) }}s</td>
                        <td>{{ test.steps_passed }}/{{ test.steps_passed + test.steps_failed + test.steps_skipped }}</td>
                        <td>
                            {% if test.error_message %}
                                {% if test.error_message | length > 120 %}
                                <details>
                                    <summary>{{ test.error_message[:120] }}…</summary>
                                    <div class="reason {{ test.status.value }}">{{ test.error_message }}</div>
                                </details>
                                {% else %}
                                <div class="reason {{ test.status.value }}">{{ test.error_message }}</div>
                                {% endif %}
                            {% else %}
                                <span style="color:#9ca3af;">—</span>
                            {% endif %}
                        </td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
</body>
</html>
        ''')
        
        return template.render(report_data=report_data)
    
    def _render_markdown(self, report_data: ReportData) -> str:
        """Render Markdown report."""
        lines = [
            f"# Test Automation Report",
            f"",
            f"**Project:** {report_data.project_name}  ",
            f"**Generated:** {report_data.generated_at.strftime('%Y-%m-%d %H:%M:%S')}  ",
            f"**Duration:** {report_data.execution_result.total_duration_ms / 1000:.2f}s",
            f"",
            f"## Summary",
            f"",
            f"| Metric | Count |",
            f"|--------|-------|",
            f"| Total Tests | {report_data.execution_result.total_tests} |",
            f"| Passed | {report_data.execution_result.passed} ✅ |",
            f"| Failed | {report_data.execution_result.failed} ❌ |",
            f"| Skipped | {report_data.execution_result.skipped} ⏭️ |",
            f"| Errors | {report_data.execution_result.errors} ⚠️ |",
            f"| Success Rate | {report_data.execution_result.success_rate:.1f}% |",
            f"",
            f"## Test Results",
            f"",
            f"| Test Name | Status | Duration | Steps | Failure Reason |",
            f"|-----------|--------|----------|-------|----------------|",
        ]
        
        for test in report_data.execution_result.test_results:
            status_icon = {
                TestStatus.PASSED: "✅",
                TestStatus.FAILED: "❌",
                TestStatus.SKIPPED: "⏭️",
                TestStatus.ERROR: "⚠️"
            }.get(test.status, "❓")
            
            total_steps = test.steps_passed + test.steps_failed + test.steps_skipped
            # Truncate long error messages and strip newlines for the table cell
            reason = "—"
            if test.error_message:
                reason = test.error_message.replace("\n", " ").replace("|", "\\|").strip()
                if len(reason) > 120:
                    reason = reason[:120] + "…"
            lines.append(
                f"| {test.scenario_name} | {status_icon} {test.status.value.upper()} | "
                f"{test.duration_ms / 1000:.2f}s | {test.steps_passed}/{total_steps} | {reason} |"
            )
        
        return "\n".join(lines)
    
    def generate_all_reports(self, report_data: ReportData) -> Dict[str, str]:
        """Generate all report formats."""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        reports = {
            'json': self.generate_json_report(report_data, f"report_{timestamp}.json"),
            'html': self.generate_html_report(report_data, f"report_{timestamp}.html"),
            'markdown': self.generate_markdown_report(report_data, f"report_{timestamp}.md")
        }
        
        logger.info(f"All reports generated in {self.output_dir}")
        return reports
