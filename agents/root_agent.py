"""Root orchestrator — thin LangGraph runner replacing the hand-rolled loop."""

import logging
from typing import Dict, Any, Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from agents.base_agent import BaseAgent
from agents.graph import pipeline          # compiled LangGraph StateGraph
from models.result_models import ReportData
from utils.config_loader import load_config

logger = logging.getLogger(__name__)


class RootAgent(BaseAgent):
    """
    Root orchestrator — thin wrapper that builds the initial AgentState
    and invokes the compiled LangGraph pipeline.

    All stage logic now lives in agents/graph.py.
    """

    def __init__(
        self,
        config_path: str = "./config.yaml",
        **kwargs
    ):
        """Initialize root agent."""
        super().__init__(
            name="Root Orchestrator Agent",
            description="Manages all sub-agents and coordinates the test automation workflow",
            **kwargs
        )
        self.config = self._load_config(config_path)
        self.console = Console()

    def execute(
        self,
        spec_path: str,
        swagger_url: Optional[str] = None,
        base_url: Optional[str] = None,
        stage: Optional[str] = None
    ) -> Optional[ReportData]:
        """
        Run the full test-automation pipeline via LangGraph.

        Args:
            spec_path:   Path to the OpenAPI spec file.
            swagger_url: Live Swagger URL used for contract validation.
            base_url:    Base URL of the API under test.
            stage:       Stop after this stage (same names as --stage CLI flag).

        Returns:
            ReportData if the pipeline ran to completion, else None.
        """
        self.console.print(Panel.fit(
            "[bold cyan]Test Automation Agent System[/bold cyan]\n"
            "[dim]Automated API Testing from OpenAPI Specifications[/dim]",
            border_style="cyan"
        ))

        try:
            # ── Build the initial state and invoke the LangGraph pipeline ──────
            initial_state = {
                "config":      self.config,
                "spec_path":   spec_path,
                "swagger_url": swagger_url,
                "base_url":    base_url,
                "stage":       stage,
            }

            logger.info("Starting LangGraph pipeline …")
            final_state = pipeline.invoke(initial_state)

            # ── Surface any error stored by a node ─────────────────────────────
            if final_state.get("error"):
                raise RuntimeError(final_state["error"])

            report_data: Optional[ReportData] = final_state.get("report_data")

            if report_data:
                self._display_results_summary(report_data)

            return report_data

        except Exception as e:
            self.console.print(f"\n[bold red]Error:[/bold red] {str(e)}")
            logger.error("Pipeline failed: %s", str(e), exc_info=True)
            raise

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """Load configuration from YAML file, then overlay environment variables."""
        return load_config(config_path)

    def _display_results_summary(self, report_data: ReportData) -> None:
        """Print a Rich table summarising the test-execution results."""
        result = report_data.execution_result

        table = Table(title="Test Execution Summary", show_header=True, header_style="bold cyan")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", justify="right")

        table.add_row("Total Tests",  str(result.total_tests))
        table.add_row("Passed",       f"[green]{result.passed}[/green]")
        table.add_row("Failed",       f"[red]{result.failed}[/red]")
        table.add_row("Skipped",      f"[yellow]{result.skipped}[/yellow]")
        table.add_row("Errors",       f"[red]{result.errors}[/red]")
        table.add_row(
            "Success Rate",
            f"[{'green' if result.success_rate >= 80 else 'yellow'}]{result.success_rate:.1f}%[/]",
        )
        table.add_row("Duration", f"{result.total_duration_ms / 1000:.2f}s")

        self.console.print()
        self.console.print(table)

        if result.failed == 0 and result.errors == 0:
            self.console.print("\n[bold green]✓ All tests passed![/bold green]")
        else:
            self.console.print(f"\n[bold yellow]⚠ {result.failed + result.errors} tests failed[/bold yellow]")

        cfg_reports = self.config.get("reporting", {}).get("output_dir", "./generated/reports")
        self.console.print(f"\n[dim]Reports generated in: {cfg_reports}/[/dim]")
