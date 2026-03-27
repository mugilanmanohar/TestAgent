"""Shared LangGraph state TypedDict for the test-automation pipeline."""

from typing import Any, Dict, List, Optional
from typing_extensions import TypedDict


class AgentState(TypedDict, total=False):
    """
    Typed state object that flows through every node in the LangGraph pipeline.

    Fields are *total=False* (all optional at the key level) so that each node
    only needs to return the fields it produces; LangGraph merges partial dicts
    into the running state automatically.
    """

    # ── Input / configuration ─────────────────────────────────────────────────
    config: Dict[str, Any]          # Loaded YAML config dict
    spec_path: str                  # Path to the OpenAPI spec file
    swagger_url: Optional[str]      # Live Swagger URL for contract validation
    base_url: Optional[str]         # Base URL of the API under test
    stage: Optional[str]            # Stop-after-stage flag (CLI --stage)
    project_name: Optional[str]     # Friendly name derived from spec title

    # ── Pipeline artefacts (produced by each node) ────────────────────────────
    spec: Optional[Any]                       # OpenAPISpec (from node_parse_spec)
    dependencies: Optional[Any]              # Dependency graph (from node_analyze_dependencies)
    execution_order: Optional[List[str]]     # Ordered endpoint IDs
    validation_results: Optional[List[Any]]  # List[ValidationResult]
    test_data: Optional[Dict[str, Any]]      # Schema-keyed test data
    testdata_dir: Optional[str]              # Path to testdata/ JSON files directory
    test_suite: Optional[Any]                # TestSuite (from node_create_test_cases)
    test_case_review: Optional[Any]          # ReviewFeedback (from node_review_test_cases)
    generated_scripts: Optional[Dict[str, str]]  # feature_name → script path
    script_review: Optional[Any]             # ReviewFeedback (from node_review_scripts)
    report_data: Optional[Any]               # ReportData (from node_execute_and_report)

    # ── Error propagation ─────────────────────────────────────────────────────
    error: Optional[str]

    # ── Internal retry counters (must be in state so they survive graph hops) ─
    _tc_review_retries: int       # Incremented by node_review_test_cases
    _script_review_retries: int   # Incremented by node_review_scripts
    _exec_retries: int            # Incremented by node_analyze_failures
    _failure_context: Optional[Dict[str, Any]]  # LLM diagnosis from node_analyze_failures
    # fix_target: which node to route back to after failure analysis
    # values: "generate_test_data" | "create_test_cases" | "generate_scripts" | None
    _fix_target: Optional[str]
