"""
LangGraph orchestration graph for the test-automation pipeline.

Replaces the hand-rolled loop in root_agent.py with a proper StateGraph
so every stage is:
  - A named node with a single responsibility
  - Independently retryable / inspectable
  - Wired together with typed edges (including conditional review loops)

Graph topology
──────────────
  parse_spec
     │
  analyze_dependencies
     │
  validate_spec
     │
  generate_test_data
     │
  create_test_cases
     │
  review_test_cases  ──(needs_changes, max 2 retries)──► create_test_cases
     │ (approved / max retries hit)
  generate_scripts
     │
  review_scripts  ──(needs_changes, max 2 retries)──► generate_scripts
     │ (approved / max retries hit)
  execute_and_report
     │
  END
"""

import logging
import json
import os
from pathlib import Path
from typing import Any, Dict, Literal

from langgraph.graph import StateGraph, END

from models.agent_state import AgentState
from models.result_models import ReviewFeedback

# Absolute project root — safe regardless of working directory
_PROJECT_ROOT = Path(__file__).parent.parent
_GENERATED   = _PROJECT_ROOT / "generated"
from agents.validation_agent import ValidationAgent
from agents.test_data_generator_agent import TestDataGeneratorAgent
from agents.test_case_creation_agent import TestCaseCreationAgent
from agents.test_case_reviewer_agent import TestCaseReviewerAgent
from agents.test_script_generation_agent import TestScriptGenerationAgent
from agents.test_script_reviewer_agent import TestScriptReviewerAgent
from agents.test_execution_agent import TestExecutionAgent
from agents.base_agent import BaseAgent
from utils.openapi_parser import OpenAPIParser
from utils.dependency_resolver import DependencyResolver

logger = logging.getLogger(__name__)

# ── Maximum review-loop retries ───────────────────────────────────────────────
# These are FALLBACK values used only when the config key is absent.
# Live values are read from state["config"]["self_healing"] at runtime.
MAX_REVIEW_RETRIES = 2
MAX_EXEC_RETRIES   = 3  # default self-healing execution retries


def _self_healing_cfg(state: AgentState) -> dict:
    """Return the self_healing config block, with safe defaults."""
    return state.get("config", {}).get("self_healing", {})


def _max_exec_retries(state: AgentState) -> int:
    """How many self-heal loops are allowed (from config, or constant fallback)."""
    return int(_self_healing_cfg(state).get("max_retries", MAX_EXEC_RETRIES))


def _self_healing_enabled(state: AgentState) -> bool:
    """Whether self-healing is enabled at all (default: True)."""
    return bool(_self_healing_cfg(state).get("enabled", True))

# ── Agent factory helpers ─────────────────────────────────────────────────────

def _agent_kwargs(state: AgentState) -> Dict[str, Any]:
    """Extract BaseAgent constructor kwargs from state config."""
    cfg = state.get("config", {})
    return {
        "openai_api_key": os.getenv("OPENAI_API_KEY"),
        "model": cfg.get("openai", {}).get("model", "gpt-4-turbo-preview"),
    }


# ── Node implementations ──────────────────────────────────────────────────────

def node_parse_spec(state: AgentState) -> Dict[str, Any]:
    """Stage 1 — Load and parse the OpenAPI specification file."""
    logger.info("[Graph] Stage 1: Parsing OpenAPI spec → %s", state["spec_path"])
    parser = OpenAPIParser()
    parser.load_spec(state["spec_path"])
    spec = parser.parse()
    logger.info("[Graph]   Found %d endpoints in '%s'", len(spec.endpoints), spec.info.get("title", "?"))
    return {"spec": spec, "project_name": spec.info.get("title", "API Test Suite")}


def node_analyze_dependencies(state: AgentState) -> Dict[str, Any]:
    """Stage 2 — Build a dependency graph and determine execution order."""
    logger.info("[Graph] Stage 2: Analysing dependencies …")
    resolver = DependencyResolver()
    dependencies = resolver.analyze_dependencies(state["spec"])
    execution_order = resolver.get_execution_order()
    logger.info("[Graph]   %d relationships, %d endpoints ordered", len(dependencies), len(execution_order))
    return {"dependencies": dependencies, "execution_order": execution_order}


def node_validate_spec(state: AgentState) -> Dict[str, Any]:
    """Stage 3 — Validate each endpoint against the live Swagger spec."""
    logger.info("[Graph] Stage 3: Validating spec …")
    agent = ValidationAgent(**_agent_kwargs(state))
    results = agent.execute(
        spec=state["spec"],
        swagger_url=state.get("swagger_url"),
        base_url=state.get("base_url"),
    )
    passed = sum(1 for r in results if r.is_valid)
    logger.info("[Graph]   Validation: %d/%d passed", passed, len(results))
    return {"validation_results": results}


def node_generate_test_data(state: AgentState) -> Dict[str, Any]:
    """Stage 4 — Generate valid/invalid/edge-case data from OpenAPI schemas."""
    logger.info("[Graph] Stage 4: Generating test data …")
    agent = TestDataGeneratorAgent(**_agent_kwargs(state))
    testdata_dir = str(_GENERATED / "testdata")
    test_data = agent.execute(state["spec"], testdata_dir=testdata_dir)
    logger.info("[Graph]   Test data generated for %d schemas → %s", len(test_data.get("valid_data", {})), testdata_dir)
    return {"test_data": test_data, "testdata_dir": testdata_dir}


def node_create_test_cases(state: AgentState) -> Dict[str, Any]:
    """Stage 5 — Create Cucumber feature files from validated endpoints."""
    logger.info("[Graph] Stage 5: Creating test cases …")
    agent = TestCaseCreationAgent(**_agent_kwargs(state))
    test_suite = agent.execute(
        spec=state["spec"],
        validation_results=state["validation_results"],
        execution_order=state["execution_order"],
        test_data=state.get("test_data"),
        output_dir=str(_GENERATED / "testcases"),
    )
    total_scenarios = sum(len(tc.scenarios) for tc in test_suite.test_cases)
    logger.info("[Graph]   Created %d test cases / %d scenarios", len(test_suite.test_cases), total_scenarios)
    return {"test_suite": test_suite}


def node_review_test_cases(state: AgentState) -> Dict[str, Any]:
    """Stage 6 — AI review of test cases; feeds back into Stage 5 if needed."""
    logger.info("[Graph] Stage 6: Reviewing test cases …")
    agent = TestCaseReviewerAgent(**_agent_kwargs(state))
    review = agent.execute(state["test_suite"])
    logger.info("[Graph]   Test case review status: %s", review.status)

    # Increment retry counter HERE (inside the node) so the value is persisted
    # into LangGraph state before the router reads it.
    # The router then reads the already-incremented value and compares against MAX.
    current_retries: int = state.get("_tc_review_retries", 0)  # type: ignore[typeddict-item]
    new_retries = current_retries + 1 if review.status == "needs_changes" else current_retries
    return {"test_case_review": review, "_tc_review_retries": new_retries}


def node_generate_scripts(state: AgentState) -> Dict[str, Any]:
    """Stage 7 — Generate executable pytest-bdd scripts."""
    logger.info("[Graph] Stage 7: Generating test scripts …")
    agent = TestScriptGenerationAgent(**_agent_kwargs(state))
    scripts = agent.execute(
        test_suite=state["test_suite"],
        spec=state["spec"],
        test_data=state.get("test_data"),
        output_dir=str(_GENERATED / "testscripts"),
        framework="pytest-bdd",
        testdata_dir=state.get("testdata_dir", str(_GENERATED / "testdata")),
    )
    logger.info("[Graph]   Generated %d scripts", len(scripts))
    return {"generated_scripts": scripts}


def node_review_scripts(state: AgentState) -> Dict[str, Any]:
    """Stage 8 — AI review of generated scripts; feeds back into Stage 7 if needed."""
    logger.info("[Graph] Stage 8: Reviewing test scripts …")
    agent = TestScriptReviewerAgent(**_agent_kwargs(state))
    review = agent.execute(
        generated_scripts=state["generated_scripts"],
        spec=state["spec"],
    )
    logger.info("[Graph]   Script review status: %s", review.status)

    # Same pattern: increment counter inside the node so it persists in state.
    current_retries: int = state.get("_script_review_retries", 0)  # type: ignore[typeddict-item]
    new_retries = current_retries + 1 if review.status == "needs_changes" else current_retries
    return {"script_review": review, "_script_review_retries": new_retries}


def node_execute_and_report(state: AgentState) -> Dict[str, Any]:
    """Stage 9 — Run pytest, collect results, generate HTML/JSON/Markdown reports."""
    logger.info("[Graph] Stage 9: Executing tests and generating reports …")
    cfg = state.get("config", {})
    reports_dir = cfg.get("reporting", {}).get("output_dir") or str(_GENERATED / "reports")

    agent = TestExecutionAgent(**_agent_kwargs(state))
    report_data = agent.execute(
        test_suite=state["test_suite"],
        test_scripts_dir=str(_GENERATED / "testscripts"),
        project_name=state.get("project_name", "API Test Suite"),
        parallel=False,
        reports_dir=reports_dir,
    )
    # Attach review and validation data to the report
    report_data.review_feedbacks = [
        r for r in [state.get("test_case_review"), state.get("script_review")] if r
    ]
    report_data.validation_results = state.get("validation_results", [])

    logger.info(
        "[Graph]   Execution complete — passed=%d failed=%d",
        report_data.execution_result.passed,
        report_data.execution_result.failed,
    )
    return {"report_data": report_data}


# ── Conditional edge routing ──────────────────────────────────────────────────

def route_after_tc_review(state: AgentState) -> Literal["create_test_cases", "generate_scripts"]:
    """
    After reviewing test cases:
      - If approved  → move on to script generation
      - If needs_changes AND retries < MAX → loop back to recreate
      - If retries exhausted → move on anyway (log warning)

    NOTE: _tc_review_retries is already incremented by node_review_test_cases
    before this router runs, so we compare against MAX_REVIEW_RETRIES directly.
    """
    review: ReviewFeedback = state.get("test_case_review")
    retries: int = state.get("_tc_review_retries", 0)  # type: ignore[typeddict-item]

    if review and review.status == "needs_changes" and retries <= MAX_REVIEW_RETRIES:
        logger.warning(
            "[Graph] Test case review needs_changes (attempt %d/%d) — regenerating …",
            retries, MAX_REVIEW_RETRIES,
        )
        return "create_test_cases"

    if review and review.status == "needs_changes":
        logger.warning("[Graph] Max test-case review retries reached — proceeding with current cases")
    return "generate_scripts"


def route_after_script_review(state: AgentState) -> Literal["generate_scripts", "execute_and_report"]:
    """
    After reviewing scripts:
      - If approved  → execute tests
      - If needs_changes AND retries < MAX → loop back to regenerate
      - If retries exhausted → execute anyway

    NOTE: _script_review_retries is already incremented by node_review_scripts.
    """
    review: ReviewFeedback = state.get("script_review")
    retries: int = state.get("_script_review_retries", 0)  # type: ignore[typeddict-item]

    if review and review.status == "needs_changes" and retries <= MAX_REVIEW_RETRIES:
        logger.warning(
            "[Graph] Script review needs_changes (attempt %d/%d) — regenerating …",
            retries, MAX_REVIEW_RETRIES,
        )
        return "generate_scripts"

    if review and review.status == "needs_changes":
        logger.warning("[Graph] Max script review retries reached — proceeding to execution")
    return "execute_and_report"


def node_analyze_failures(state: AgentState) -> Dict[str, Any]:
    """Stage 10 — LLM analyses test failures and decides which node to re-route to.

    Reads the pytest execution results, extracts failed tests and their error
    messages, then asks GPT to diagnose the root cause and recommend a fix target:

      • "generate_test_data"  — invalid/edge-case data was accepted as valid (data issue)
      • "create_test_cases"   — scenario step text caused wrong API call (test case issue)
      • "generate_scripts"    — generated Python code was wrong (script issue)
      • "none"                — failures are real API bugs, nothing to fix

    The diagnosis is stored in state as `_failure_context` and the routing
    decision as `_fix_target`.
    """
    report_data = state.get("report_data")
    if not report_data:
        return {"_fix_target": "none", "_exec_retries": state.get("_exec_retries", 0) + 1}

    exec_result = report_data.execution_result
    if exec_result.failed == 0:
        logger.info("[Graph] All tests passed — no failure analysis needed.")
        return {"_fix_target": "none", "_exec_retries": state.get("_exec_retries", 0) + 1}

    logger.info("[Graph] Stage 10: Analysing %d test failure(s) with LLM …", exec_result.failed)

    # ── Collect failure details ───────────────────────────────────────────────
    failures = []
    for result in getattr(exec_result, "test_results", []):
        if getattr(result, "status", "") in ("failed", "error"):
            failures.append({
                "test_name": getattr(result, "test_name", "?"),
                "error":     getattr(result, "error_message", "") or getattr(result, "error", ""),
            })

    if not failures:
        # Fallback: parse from the raw output field if test_results not populated
        raw = getattr(exec_result, "output", "") or ""
        for line in raw.splitlines():
            if "AssertionError" in line or "FAILED" in line:
                failures.append({"test_name": line[:120], "error": line[:120]})

    failures_summary = json.dumps(failures[:10], indent=2)

    # ── Build LLM prompt ─────────────────────────────────────────────────────
    system_prompt = """You are an expert QA automation engineer diagnosing pytest-bdd test failures.

Given a list of test failures, identify the ROOT CAUSE and recommend which pipeline stage should be re-run to fix it.

Choose ONE of these fix targets:
- "generate_test_data"  : the test data sent to the API was wrong (e.g. invalid data was accepted as valid, missing required fields were not truly missing, wrong types were accepted)
- "create_test_cases"   : the BDD scenario itself is wrong (e.g. wrong expected status code, wrong step text)
- "generate_scripts"    : the generated Python step code is wrong (e.g. wrong HTTP method used, wrong JSON path to extract ID)
- "none"                : the failures are genuine API bugs, not test generation issues

Return ONLY a JSON object:
{
  "fix_target": "<one of the four values above>",
  "reason": "<one sentence explanation>",
  "affected_schemas": ["<schema1>", ...],
  "affected_endpoints": ["<endpoint1>", ...]
}"""

    user_prompt = f"""These pytest-bdd tests failed against the live API:

{failures_summary}

Total: {exec_result.failed} failed, {exec_result.passed} passed out of {exec_result.total_tests} tests.

Diagnose the root cause and recommend a fix target."""

    # ── Call LLM ─────────────────────────────────────────────────────────────
    try:
        from openai import OpenAI
        client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), timeout=60.0)
        model  = state.get("config", {}).get("openai", {}).get("model", "gpt-4-turbo-preview")
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt},
            ],
            temperature=0.3,
        )
        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.split("```", 2)[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.rsplit("```", 1)[0].strip()

        diagnosis = json.loads(raw)
        fix_target = diagnosis.get("fix_target", "none")
        reason     = diagnosis.get("reason", "")
        logger.info("[Graph]   LLM diagnosis → fix_target='%s'  reason: %s", fix_target, reason)

    except Exception as exc:
        logger.warning("[Graph]   LLM failure analysis failed: %s — defaulting to generate_test_data", exc)
        diagnosis  = {"fix_target": "generate_test_data", "reason": str(exc)}
        fix_target = "generate_test_data"

    new_retries = state.get("_exec_retries", 0) + 1
    return {
        "_fix_target":      fix_target,
        "_failure_context": diagnosis,
        "_exec_retries":    new_retries,
    }


def route_after_execution(state: AgentState) -> Literal[
    "generate_test_data", "create_test_cases", "generate_scripts", "__end__"
]:
    """Route after execution + failure analysis.

    Reads self_healing config from state:
      - self_healing.enabled (bool, default True)  — master on/off switch
      - self_healing.max_retries (int, default 3)  — how many loops are allowed

    If there are failures AND healing is enabled AND retries < max_retries:
      → route to the node the LLM recommends
    Otherwise:
      → END
    """
    retries     = state.get("_exec_retries", 0)
    fix_target  = state.get("_fix_target", "none")
    report_data = state.get("report_data")
    failed      = getattr(getattr(report_data, "execution_result", None), "failed", 0)
    max_retries = _max_exec_retries(state)
    enabled     = _self_healing_enabled(state)

    # ── Always end if nothing failed or LLM said nothing to fix ─────────────
    if failed == 0 or fix_target == "none":
        return "__end__"

    # ── Self-healing disabled via config ─────────────────────────────────────
    if not enabled:
        logger.warning(
            "[Graph] Self-healing is DISABLED in config (self_healing.enabled=false) — "
            "%d test(s) failed but no retry will be attempted.", failed
        )
        return "__end__"

    # ── Retry limit reached ──────────────────────────────────────────────────
    if retries >= max_retries:
        logger.warning(
            "[Graph] Self-healing limit reached (%d/%d retries) — giving up. "
            "%d test(s) still failing.", retries, max_retries, failed
        )
        return "__end__"

    # ── Perform one more self-heal ───────────────────────────────────────────
    logger.info(
        "[Graph] Self-healing: routing back to '%s' (retry %d/%d, config max=%d)",
        fix_target, retries, max_retries, max_retries,
    )
    valid_targets = {"generate_test_data", "create_test_cases", "generate_scripts"}
    if fix_target in valid_targets:
        return fix_target  # type: ignore[return-value]

    return "__end__"


# ── Stage-gate: stop after a specific stage if --stage flag was given ─────────

def route_after_stage(node_name: str):
    """
    Returns a routing function that halts at END if the requested stage matches,
    otherwise continues to `next_node`.
    """
    # Map CLI stage names to the node that should be the LAST to run
    STAGE_STOPS = {
        "parse":           "parse_spec",
        "dependencies":    "analyze_dependencies",
        "validation":      "validate_spec",
        "test_data":       "generate_test_data",
        "test_cases":      "create_test_cases",
        "review_cases":    "review_test_cases",
        "generate_scripts":"generate_scripts",
        "review_scripts":  "review_scripts",
    }

    def _route(state: AgentState) -> Literal["continue", "__end__"]:
        requested_stage = state.get("stage")
        if requested_stage and STAGE_STOPS.get(requested_stage) == node_name:
            logger.info("[Graph] Stopping after stage '%s' as requested", requested_stage)
            return "__end__"
        return "continue"

    return _route


# ── Graph assembly ────────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    """
    Assemble and compile the full pipeline StateGraph.

    Returns the compiled graph (call .invoke(initial_state) to run it).
    """
    graph = StateGraph(AgentState)

    # Register all nodes
    graph.add_node("parse_spec",            node_parse_spec)
    graph.add_node("analyze_dependencies",  node_analyze_dependencies)
    graph.add_node("validate_spec",         node_validate_spec)
    graph.add_node("generate_test_data",    node_generate_test_data)
    graph.add_node("create_test_cases",     node_create_test_cases)
    graph.add_node("review_test_cases",     node_review_test_cases)
    graph.add_node("generate_scripts",      node_generate_scripts)
    graph.add_node("review_scripts",        node_review_scripts)
    graph.add_node("execute_and_report",    node_execute_and_report)
    graph.add_node("analyze_failures",      node_analyze_failures)

    # Entry point
    graph.set_entry_point("parse_spec")

    # ── Stage-gated linear edges ───────────────────────────────────────────────
    # Each stage checks whether to stop here or continue to the next node.
    graph.add_conditional_edges(
        "parse_spec",
        route_after_stage("parse_spec"),
        {"continue": "analyze_dependencies", "__end__": END},
    )
    graph.add_conditional_edges(
        "analyze_dependencies",
        route_after_stage("analyze_dependencies"),
        {"continue": "validate_spec", "__end__": END},
    )
    graph.add_conditional_edges(
        "validate_spec",
        route_after_stage("validate_spec"),
        {"continue": "generate_test_data", "__end__": END},
    )
    graph.add_conditional_edges(
        "generate_test_data",
        route_after_stage("generate_test_data"),
        {"continue": "create_test_cases", "__end__": END},
    )
    graph.add_conditional_edges(
        "create_test_cases",
        route_after_stage("create_test_cases"),
        {"continue": "review_test_cases", "__end__": END},
    )

    # ── Review loop: test cases ────────────────────────────────────────────────
    graph.add_conditional_edges(
        "review_test_cases",
        lambda s: (
            END if (s.get("stage") and route_after_stage("review_test_cases")(s) == "__end__")
            else route_after_tc_review(s)
        ),
        {"create_test_cases": "create_test_cases", "generate_scripts": "generate_scripts", END: END},
    )

    graph.add_conditional_edges(
        "generate_scripts",
        route_after_stage("generate_scripts"),
        {"continue": "review_scripts", "__end__": END},
    )

    # ── Review loop: scripts ───────────────────────────────────────────────────
    graph.add_conditional_edges(
        "review_scripts",
        lambda s: (
            END if (s.get("stage") and route_after_stage("review_scripts")(s) == "__end__")
            else route_after_script_review(s)
        ),
        {"generate_scripts": "generate_scripts", "execute_and_report": "execute_and_report", END: END},
    )

    # ── Self-healing execution loop ────────────────────────────────────────────
    # execute_and_report → analyze_failures → (fix_target OR END)
    graph.add_edge("execute_and_report", "analyze_failures")
    graph.add_conditional_edges(
        "analyze_failures",
        route_after_execution,
        {
            "generate_test_data": "generate_test_data",
            "create_test_cases":  "create_test_cases",
            "generate_scripts":   "generate_scripts",
            "__end__":            END,
        },
    )

    return graph.compile()


# ── Convenience: pre-built compiled graph (import and call .invoke) ───────────
pipeline = build_graph()
