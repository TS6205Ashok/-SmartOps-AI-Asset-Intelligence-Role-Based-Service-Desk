"""
LangGraph Workflow — the central orchestration engine.

Defines the AssetState TypedDict and builds the full StateGraph
connecting all 10 agents in the correct pipeline order.

Pipeline:
  upload → clean → research → merge → features → predict → reason → memory → report
"""

from typing import Any, Dict, List, Optional, TypedDict

import pandas as pd

try:
    from langgraph.graph import StateGraph, END
    HAS_LANGGRAPH = True
except ImportError:
    StateGraph = None
    END = None
    HAS_LANGGRAPH = False

from agents.upload_agent import upload_node
from agents.cleaning_agent import cleaning_node
from agents.research_agent import research_node
from agents.merge_agent import merge_node
from agents.feature_agent import feature_node
from agents.prediction_agent import prediction_node
from agents.reasoning_agent import reasoning_node
from agents.memory_agent import memory_node
from agents.report_agent import report_node
from utils.logger import get_logger

logger = get_logger(__name__)


# ── State Schema ──────────────────────────────────────────────────────────────

class AssetState(TypedDict, total=False):
    # Input
    file_input: Any
    filename: str
    session_id: str
    run_research: bool          # Toggle web research (can be slow)
    run_reporting: bool         # Toggle report generation

    # Pipeline data
    raw_df: Optional[pd.DataFrame]
    cleaned_df: Optional[pd.DataFrame]
    enriched_df: Optional[pd.DataFrame]
    features_df: Optional[pd.DataFrame]
    predictions_df: Optional[pd.DataFrame]

    # Research
    web_research: Dict[str, Any]

    # LLM outputs
    asset_explanations: Dict[str, str]
    llm_fleet_summary: str
    recommendations: List[Dict]
    llm_patterns: str

    # Reports
    validation_report: Dict
    cleaning_report: Dict
    merge_report: Dict
    feature_report: Dict
    model_metrics: Dict
    feature_importance: Dict
    report_paths: Dict[str, str]
    upload_path: str

    # Memory
    memory_agent: Any

    # Meta
    errors: List[str]
    status: str


# ── Conditional Edges ─────────────────────────────────────────────────────────

def should_run_research(state: AssetState) -> str:
    """Decide whether to run web research based on state flag and data availability."""
    if state.get("status") == "upload_failed":
        return "end"
    if state.get("run_research", True):
        return "research"
    return "merge"  # Skip research, merge with empty web_research


def should_run_reports(state: AssetState) -> str:
    """Decide whether to generate reports."""
    if state.get("run_reporting", True):
        return "report"
    return "end"


# ── Graph Build ───────────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    """
    Construct and compile the full LangGraph pipeline.

    Returns:
        Compiled StateGraph ready for invocation.
    """
    if not HAS_LANGGRAPH:
        raise RuntimeError("langgraph is not installed. Use run_pipeline() fallback mode.")

    graph = StateGraph(AssetState)

    # Register all nodes
    graph.add_node("upload", upload_node)
    graph.add_node("clean", cleaning_node)
    graph.add_node("research", research_node)
    graph.add_node("merge", merge_node)
    graph.add_node("features", feature_node)
    graph.add_node("predict", prediction_node)
    graph.add_node("reason", reasoning_node)
    graph.add_node("memory", memory_node)
    graph.add_node("report", report_node)

    # Entry point
    graph.set_entry_point("upload")

    # Linear pipeline with conditional research
    graph.add_edge("upload", "clean")
    graph.add_conditional_edges(
        "clean",
        should_run_research,
        {
            "research": "research",
            "merge": "merge",
            "end": END,
        },
    )
    graph.add_edge("research", "merge")
    graph.add_edge("merge", "features")
    graph.add_edge("features", "predict")
    graph.add_edge("predict", "reason")
    graph.add_edge("reason", "memory")

    graph.add_conditional_edges(
        "memory",
        should_run_reports,
        {
            "report": "report",
            "end": END,
        },
    )
    graph.add_edge("report", END)

    compiled = graph.compile()
    logger.info("LangGraph pipeline compiled successfully")
    return compiled


# ── Convenience Runner ────────────────────────────────────────────────────────

def run_pipeline(
    file_input: Any,
    filename: str,
    session_id: str = "",
    run_research: bool = True,
    run_reporting: bool = True,
) -> AssetState:
    """
    Run the full LangGraph pipeline synchronously.

    Args:
        file_input: File bytes, path, or Streamlit UploadedFile
        filename: Original filename
        session_id: Optional session ID for memory continuity
        run_research: Whether to run web research (slower but enriched)
        run_reporting: Whether to generate reports

    Returns:
        Final AssetState dict with all pipeline outputs
    """
    initial_state: AssetState = {
        "file_input": file_input,
        "filename": filename,
        "session_id": session_id,
        "run_research": run_research,
        "run_reporting": run_reporting,
        "web_research": {},
        "errors": [],
        "status": "starting",
    }

    logger.info(f"Starting pipeline for '{filename}' (research={run_research})")

    try:
        if HAS_LANGGRAPH:
            graph = build_graph()
            final_state = graph.invoke(initial_state)
        else:
            # Sequential fallback when langgraph is unavailable.
            state = upload_node(initial_state)
            state = cleaning_node(state)
            if run_research and state.get("status") != "upload_failed":
                state = research_node(state)
            state = merge_node(state)
            state = feature_node(state)
            state = prediction_node(state)
            state = reasoning_node(state)
            state = memory_node(state)
            if run_reporting:
                state = report_node(state)
            final_state = state

        logger.info(f"Pipeline complete. Status: {final_state.get('status')}")
        return final_state
    except Exception as e:
        logger.error(f"Pipeline failed: {e}", exc_info=True)
        initial_state["errors"] = [str(e)]
        initial_state["status"] = "pipeline_failed"
        return initial_state
