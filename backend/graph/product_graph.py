"""Product-level LangGraph pipeline.

New workflow (one Gemini call for the whole label):

    START → research (batch PubChem/PubMed) → evidence (Python)
          → safety (ONE Gemini call, batched only if oversized)
          → report (Python templates) → END

The previous per-ingredient graph issued two Gemini calls per ingredient; that
fan-out has been removed and its responsibilities folded into the batch nodes
here, so the number of Gemini calls no longer grows with the number of
ingredients (for a normal-sized label it is exactly one call).
"""

import logging

from langgraph.graph import StateGraph, START, END

from agents.evidence_agent import assess_evidence
from agents.report_agent import create_product_report
from agents.research_agent import build_research_object
from agents.safety_agent import assess_safety
from graph.state import ProductState
from services.gemini_limiter import snapshot_stats

logger = logging.getLogger("ingredientsight.graph")


def research_node(state: ProductState):
    cache = state.setdefault("cache", {})
    research = build_research_object(
        state["ingredients"],
        product_name=state.get("product_name"),
        cache=cache,
    )
    return {"research": research, "cache": cache}


def evidence_node(state: ProductState):
    return {"evidence": assess_evidence(state["research"])}


def safety_node(state: ProductState):
    before = snapshot_stats()
    safety = assess_safety(
        state["research"],
        state["evidence"],
        product_name=state.get("product_name"),
        product_type=state.get("product_type"),
    )
    after = snapshot_stats()
    calls = after["calls"] - before["calls"]
    logger.info(
        "Safety assessment complete: %d Gemini call(s) for %d ingredient(s) in %d batch(es).",
        calls,
        len(safety.get("ingredients", [])),
        safety.get("batches", 0),
    )
    return {"safety": safety, "gemini_calls": state.get("gemini_calls", 0) + calls}


def report_node(state: ProductState):
    report = create_product_report(
        state.get("product_name"),
        state.get("product_type"),
        state["ingredients"],
        state["research"],
        state["evidence"],
        state["safety"],
        gemini_calls=state.get("gemini_calls"),
    )
    return {"report": report}


def build_product_graph():
    graph = StateGraph(ProductState)
    graph.add_node("research", research_node)
    graph.add_node("evidence", evidence_node)
    graph.add_node("safety", safety_node)
    graph.add_node("report", report_node)
    graph.add_edge(START, "research")
    graph.add_edge("research", "evidence")
    graph.add_edge("evidence", "safety")
    graph.add_edge("safety", "report")
    graph.add_edge("report", END)
    return graph.compile()


product_graph = build_product_graph()


def run_product_analysis(
    ingredients: list[str],
    product_name: str | None = None,
    product_type: str | None = None,
) -> dict:
    """Run the full product pipeline and report the Gemini calls it made."""
    before = snapshot_stats()
    result = product_graph.invoke(
        {
            "ingredients": ingredients,
            "product_name": product_name,
            "product_type": product_type,
            "cache": {},
        }
    )
    after = snapshot_stats()
    calls = after["calls"] - before["calls"]
    logger.info(
        "Analysis finished for '%s': %d ingredient(s), %d Gemini call(s), %d retry(ies).",
        product_name or "product",
        len(ingredients),
        calls,
        after["retries"] - before["retries"],
    )
    result["gemini_calls"] = calls
    return result
