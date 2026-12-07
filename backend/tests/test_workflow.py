"""Tests for the optimized IngredientSight workflow.

These tests do NOT touch the network and do NOT call Gemini. The LLM is
replaced with a fake object that goes through the *real* shared limiter, so the
recorded Gemini call count reflects what the workflow actually issued.

Run with:
    python -m unittest discover -s backend/tests -t backend
"""

import json
import time
import unittest
from unittest import mock

from core.config import settings
from services import gemini_limiter
from services.gemini_limiter import (
    LLMUnavailableError,
    _is_rate_limit_error,
    _is_retryable_error,
    call_with_retry,
    reset_stats,
    snapshot_stats,
)
from services.llm_service import parse_json_object
from services.ingredient_normalizer import normalize_ingredients
from tests.helpers import make_papers, make_pubchem, make_research_object, make_research_record


# ── Fakes ───────────────────────────────────────────────────────────────────

class _FakeResponse:
    def __init__(self, content):
        self.content = content


class _FakeLLM:
    """Stand-in for ChatGoogleGenerativeAI; records prompts, returns canned JSON."""

    def __init__(self, content):
        self._content = content
        self.prompts: list[str] = []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return _FakeResponse(self._content)


def _safety_reply(names, signal="No clear concern found") -> str:
    return json.dumps(
        {
            "ingredients": [
                {
                    "name": name,
                    "normalized_name": name,
                    "overall_signal": signal,
                    "irritation_or_sensitization": "",
                    "toxicity_context": "",
                    "usage_context": "",
                    "confidence": "Low",
                    "what_is_unknown": [],
                    "consumer_note": f"note for {name}",
                }
                for name in names
            ],
            "product_summary": "overall summary",
            "notable_findings": ["finding-a"],
            "limitations": ["limit-a"],
            "consumer_guidance": "guidance",
        }
    )


def _fake_pubchem(name):
    return make_pubchem(name)


def _fake_pubmed(name, max_results=None):
    return {
        "source": "PubMed",
        "query": name,
        "papers": make_papers(1),
        "url": f"https://pubmed.ncbi.nlm.nih.gov/?term={name}",
    }


class _HttpError(Exception):
    def __init__(self, code, message=""):
        super().__init__(message or f"HTTP {code}")
        self.code = code


def _patch_llm(fake_llm):
    return mock.patch("services.llm_service.get_llm", return_value=fake_llm)


def _patch_research():
    return (
        mock.patch("agents.research_agent.search_compound", new=_fake_pubchem),
        mock.patch("agents.research_agent.search_pubmed", new=_fake_pubmed),
    )


# ── End-to-end pipeline ─────────────────────────────────────────────────────

class TestEndToEndWorkflow(unittest.TestCase):
    INGREDIENTS = ["Glycerin", "Water", "Niacinamide", "Parfum", "Tocopherol"]

    def setUp(self):
        self._orig_limiter = gemini_limiter.limiter
        gemini_limiter.limiter = gemini_limiter.SlidingWindowLimiter(
            max_calls=10_000, period_seconds=60.0, max_concurrent=4
        )
        reset_stats()

    def tearDown(self):
        gemini_limiter.limiter = self._orig_limiter

    def _run(self, ingredients):
        from graph.product_graph import run_product_analysis

        fake = _FakeLLM(_safety_reply(ingredients))
        pubchem_patch, pubmed_patch = _patch_research()
        with _patch_llm(fake), pubchem_patch, pubmed_patch:
            result = run_product_analysis(
                ingredients, product_name="Sample Product", product_type="cosmetic"
            )
        return result, fake

    def test_single_gemini_call_for_normal_list(self):
        result, fake = self._run(self.INGREDIENTS)
        self.assertEqual(result["gemini_calls"], 1)
        self.assertEqual(snapshot_stats()["calls"], 1)
        self.assertEqual(len(fake.prompts), 1)

    def test_report_agent_adds_no_gemini_call(self):
        # The whole pipeline (research → evidence → safety → report) must issue
        # exactly one Gemini request: the single Safety Agent call.
        result, _ = self._run(self.INGREDIENTS)
        self.assertEqual(snapshot_stats()["calls"], 1)
        self.assertIn("report", result)
        self.assertEqual(result["report"]["gemini_calls"], 1)

    def test_all_ingredients_researched_before_safety(self):
        result, fake = self._run(self.INGREDIENTS)
        research = result["research"]
        self.assertEqual(len(research["ingredients"]), len(self.INGREDIENTS))
        self.assertEqual(research["research_summary"]["total_ingredients"], len(self.INGREDIENTS))

        # The Safety prompt must be built from the completed research: it should
        # contain the PubChem-derived formula (research ran first) and evidence.
        prompt = fake.prompts[0]
        for name in self.INGREDIENTS:
            self.assertIn(name, prompt)
        self.assertIn("C3H8O3", prompt)  # molecular formula from the fake PubChem record
        self.assertIn("evidence_strength", prompt)

    def test_report_keeps_frontend_contract_keys(self):
        result, _ = self._run(self.INGREDIENTS)
        report = result["report"]
        for key in (
            "product_name",
            "product_type",
            "ingredient_count",
            "product_overview",
            "overall_summary",
            "ingredient_results",
            "notable_findings",
            "limitations",
            "consumer_guidance",
            "disclaimer",
        ):
            self.assertIn(key, report)

        self.assertEqual(report["ingredient_count"], len(self.INGREDIENTS))
        first = report["ingredient_results"][0]
        self.assertIn("research", first)
        self.assertIn("evidence", first)
        self.assertIn("safety", first)
        self.assertIn("papers", first["research"]["pubmed"])
        self.assertIn("pubchem", first["research"])
        self.assertIn("evidence_strength", first["evidence"])
        self.assertIn("overall_signal", first["safety"])

    def test_report_includes_sources_and_limitations(self):
        result, _ = self._run(self.INGREDIENTS)
        report = result["report"]
        self.assertTrue(report["limitations"])
        self.assertTrue(report["disclaimer"])
        sourced = [item for item in report["ingredient_results"] if item.get("sources")]
        self.assertTrue(sourced, "expected at least one ingredient with source records")
        pubchem_url = sourced[0]["research"]["pubchem"].get("url")
        self.assertTrue(pubchem_url)


# ── Safety Agent: batching, degradation, payload control ────────────────────

class TestSafetyAgent(unittest.TestCase):
    def setUp(self):
        self._orig_limiter = gemini_limiter.limiter
        gemini_limiter.limiter = gemini_limiter.SlidingWindowLimiter(
            max_calls=10_000, period_seconds=60.0, max_concurrent=4
        )
        reset_stats()

    def tearDown(self):
        gemini_limiter.limiter = self._orig_limiter

    def _research_object(self, names):
        return make_research_object([make_research_record(name) for name in names])

    def test_oversized_list_is_batched_and_order_preserved(self):
        from agents.evidence_agent import assess_evidence
        from agents.safety_agent import assess_safety

        names = ["A", "B", "C", "D", "E"]
        research = self._research_object(names)
        evidence = assess_evidence(research)
        fake = _FakeLLM(_safety_reply(names))

        with mock.patch.object(settings, "safety_batch_max_ingredients", 2), _patch_llm(fake):
            result = assess_safety(research, evidence, product_name="P")

        self.assertEqual(result["batches"], 3)
        self.assertEqual(snapshot_stats()["calls"], 3)
        self.assertEqual([item["ingredient"] for item in result["ingredients"]], names)

    def test_malformed_json_degrades_gracefully(self):
        from agents.evidence_agent import assess_evidence
        from agents.safety_agent import assess_safety

        names = ["Glycerin", "Parfum"]
        research = self._research_object(names)
        evidence = assess_evidence(research)

        with mock.patch(
            "agents.safety_agent.invoke_json", return_value={"raw_response": "not json"}
        ):
            result = assess_safety(research, evidence)

        self.assertEqual(len(result["ingredients"]), len(names))
        for item in result["ingredients"]:
            self.assertEqual(item["overall_signal"], "Insufficient evidence")
        self.assertTrue(result["limitations"])

    def test_llm_unavailable_degrades_gracefully(self):
        from agents.evidence_agent import assess_evidence
        from agents.safety_agent import assess_safety

        names = ["Glycerin"]
        research = self._research_object(names)
        evidence = assess_evidence(research)

        with mock.patch(
            "agents.safety_agent.invoke_json",
            side_effect=LLMUnavailableError("rate limited"),
        ):
            result = assess_safety(research, evidence)

        self.assertEqual(len(result["ingredients"]), 1)
        self.assertEqual(result["ingredients"][0]["overall_signal"], "Insufficient evidence")
        self.assertTrue(any("unavailable" in lim.lower() or "rate" in lim.lower() for lim in result["limitations"]))

    def test_oversized_payload_omits_abstracts_and_flags(self):
        from agents.evidence_agent import assess_evidence
        from agents.safety_agent import assess_safety

        marker = "UNIQUE_ABSTRACT_MARKER"
        record = make_research_record(
            "Glycerin",
            papers=[{"pmid": "1", "title": "t", "journal": "j", "pubdate": "2021",
                     "abstract": marker + " " + "x" * 5000,
                     "url": "https://pubmed.ncbi.nlm.nih.gov/1/"}],
        )
        research = make_research_object([record])
        evidence = assess_evidence(research)
        fake = _FakeLLM(_safety_reply(["Glycerin"]))

        # A tight char budget forces abstract omission instead of silent truncation.
        with mock.patch.object(settings, "safety_batch_max_chars", 400), _patch_llm(fake):
            assess_safety(research, evidence)

        prompt = fake.prompts[0]
        self.assertNotIn(marker, prompt)
        self.assertIn("abstracts_omitted_for_payload", prompt)

    def test_no_ingredients_returns_empty_without_calling_llm(self):
        from agents.safety_agent import assess_safety

        with mock.patch("agents.safety_agent.invoke_json") as fake_invoke:
            result = assess_safety({"ingredients": []}, {"ingredients": []})

        fake_invoke.assert_not_called()
        self.assertEqual(result["llm_status"], "no_input")
        self.assertEqual(result["batches"], 0)


# ── Evidence / Research agents are Gemini-free ──────────────────────────────

class TestResearchAndEvidence(unittest.TestCase):
    def setUp(self):
        reset_stats()

    def test_evidence_agent_makes_no_gemini_call(self):
        from agents.evidence_agent import assess_evidence, index_evidence

        research = make_research_object([make_research_record("Glycerin")])
        with mock.patch(
            "services.llm_service.get_llm", side_effect=AssertionError("must not call Gemini")
        ):
            package = assess_evidence(research)

        self.assertEqual(snapshot_stats()["calls"], 0)
        self.assertEqual(package["evidence_summary"]["total_ingredients"], 1)
        item = package["ingredients"][0]
        self.assertIn("known_facts", item)
        self.assertIn("possible_concerns", item)
        self.assertIn("evidence_strength", item)
        self.assertIn("glycerin", index_evidence(package))

    def test_research_agent_builds_combined_object(self):
        from agents.research_agent import build_research_object

        with mock.patch("agents.research_agent.search_compound", new=_fake_pubchem), mock.patch(
            "agents.research_agent.search_pubmed", new=_fake_pubmed
        ):
            result = build_research_object(["Glycerin", "Glycerin", "Water"], product_name="P")

        # Deduplicated, order preserved, every ingredient carries full record shape.
        self.assertEqual([r["name"] for r in result["ingredients"]], ["Glycerin", "Water"])
        self.assertEqual(result["research_summary"]["total_ingredients"], 2)
        self.assertEqual(result["research_summary"]["researched"], 2)
        record = result["ingredients"][0]
        for key in ("pubchem_data", "pubmed_data", "hazard_data", "sources", "missing", "research_status"):
            self.assertIn(key, record)

    def test_hazard_signals_are_attributed(self):
        from agents.research_agent import derive_hazard_data

        hazard = derive_hazard_data(
            [{"pmid": "42", "title": "Skin irritation assessment", "abstract": ""}]
        )
        self.assertTrue(hazard["signals"])
        self.assertTrue(any(s["category"] == "irritation" for s in hazard["signals"]))
        self.assertTrue(all(s["pmid"] == "42" for s in hazard["signals"]))

    def test_research_agent_makes_no_gemini_call(self):
        from agents.research_agent import build_research_object

        with mock.patch(
            "services.llm_service.get_llm", side_effect=AssertionError("must not call Gemini")
        ), mock.patch("agents.research_agent.search_compound", new=_fake_pubchem), mock.patch(
            "agents.research_agent.search_pubmed", new=_fake_pubmed
        ):
            build_research_object(["Glycerin"])
        self.assertEqual(snapshot_stats()["calls"], 0)


# ── Report Agent ────────────────────────────────────────────────────────────

class TestReportAgent(unittest.TestCase):
    def setUp(self):
        reset_stats()

    def test_report_agent_makes_no_gemini_call(self):
        from agents.evidence_agent import assess_evidence
        from agents.report_agent import create_product_report

        research = make_research_object([make_research_record("Glycerin")])
        evidence = assess_evidence(research)
        safety = {
            "ingredients": [
                {
                    "ingredient": "Glycerin",
                    "normalized_name": "Glycerin",
                    "overall_signal": "No clear concern found",
                    "confidence": "Low",
                    "what_is_unknown": [],
                    "consumer_note": "ok",
                }
            ],
            "product_summary": "s",
            "notable_findings": [],
            "limitations": [],
            "consumer_guidance": "g",
        }

        with mock.patch(
            "services.llm_service.get_llm", side_effect=AssertionError("must not call Gemini")
        ):
            report = create_product_report(
                "P", "cosmetic", ["Glycerin"], research, evidence, safety, gemini_calls=0
            )

        self.assertEqual(snapshot_stats()["calls"], 0)
        self.assertEqual(report["ingredient_count"], 1)
        self.assertEqual(report["ingredient_results"][0]["safety"]["overall_signal"],
                         "No clear concern found")


# ── Limiter / retry policy ──────────────────────────────────────────────────

class TestLimiterAndRetry(unittest.TestCase):
    def setUp(self):
        self._orig_limiter = gemini_limiter.limiter
        gemini_limiter.limiter = gemini_limiter.SlidingWindowLimiter(
            max_calls=10_000, period_seconds=60.0, max_concurrent=4
        )
        reset_stats()

    def tearDown(self):
        gemini_limiter.limiter = self._orig_limiter

    def test_retryable_error_classification(self):
        self.assertTrue(_is_retryable_error(_HttpError(429)))
        self.assertTrue(_is_retryable_error(_HttpError(503)))
        self.assertTrue(_is_retryable_error(Exception("RESOURCE_EXHAUSTED")))
        self.assertTrue(_is_retryable_error(TimeoutError("timed out")))
        self.assertFalse(_is_retryable_error(_HttpError(400, "bad request")))
        self.assertFalse(_is_retryable_error(ValueError("nope")))

    def test_rate_limit_detection(self):
        self.assertTrue(_is_rate_limit_error(_HttpError(429)))
        self.assertTrue(_is_rate_limit_error(Exception("429 RESOURCE_EXHAUSTED")))
        self.assertFalse(_is_rate_limit_error(_HttpError(503)))

    def test_retries_then_succeeds(self):
        attempts = {"n": 0}

        def flaky(prompt):
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise _HttpError(429)
            return _FakeResponse("ok")

        with mock.patch.object(settings, "gemini_retry_base_delay", 0.0), mock.patch.object(
            settings, "gemini_retry_max_delay", 0.0
        ):
            response = call_with_retry(flaky, "prompt", label="test")

        self.assertEqual(response.content, "ok")
        self.assertEqual(attempts["n"], 3)
        self.assertEqual(snapshot_stats()["calls"], 3)
        self.assertEqual(snapshot_stats()["retries"], 2)
        self.assertEqual(snapshot_stats()["rate_limited"], 2)

    def test_exhausted_retries_raise(self):
        def always_fail(prompt):
            raise _HttpError(503, "service unavailable")

        with mock.patch.object(settings, "gemini_max_retries", 2), mock.patch.object(
            settings, "gemini_retry_base_delay", 0.0
        ), mock.patch.object(settings, "gemini_retry_max_delay", 0.0):
            with self.assertRaises(LLMUnavailableError):
                call_with_retry(always_fail, "prompt", label="test")

        self.assertEqual(snapshot_stats()["failures"], 1)

    def test_non_retryable_error_propagates_immediately(self):
        def bad(prompt):
            raise ValueError("bad request")

        with self.assertRaises(ValueError):
            call_with_retry(bad, "prompt", label="test")


# ── Helpers ─────────────────────────────────────────────────────────────────

class TestUtilities(unittest.TestCase):
    def test_normalizer_preserves_order_and_dedupes(self):
        self.assertEqual(
            normalize_ingredients(["1. Water", "Glycerin", "water", "AQUA"]),
            ["Water", "Glycerin", "AQUA"],
        )

    def test_parse_json_object_handles_fences_and_prose(self):
        self.assertEqual(parse_json_object('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(parse_json_object('Here you go: {"b": 2} done'), {"b": 2})
        self.assertIsNone(parse_json_object("not json at all"))


# ── Background worker / in-memory job tracking ──────────────────────────────

class TestBackgroundWorker(unittest.TestCase):
    def setUp(self):
        self._orig_limiter = gemini_limiter.limiter
        gemini_limiter.limiter = gemini_limiter.SlidingWindowLimiter(
            max_calls=10_000, period_seconds=60.0, max_concurrent=4
        )
        reset_stats()

    def tearDown(self):
        gemini_limiter.limiter = self._orig_limiter

    def test_worker_completes_and_exposes_report(self):
        from workers.analysis_worker import get_job, get_job_report, submit_analysis

        ingredients = ["Glycerin", "Water", "Parfum"]
        fake = _FakeLLM(_safety_reply(ingredients))
        pubchem_patch, pubmed_patch = _patch_research()

        with _patch_llm(fake), pubchem_patch, pubmed_patch:
            job_id = submit_analysis(ingredients, product_name="Sample Product")

            job = None
            for _ in range(100):
                job = get_job(job_id)
                if job and job["status"] in ("completed", "failed"):
                    break
                time.sleep(0.05)

        self.assertIsNotNone(job)
        self.assertEqual(job["status"], "completed", msg=f"job error: {job.get('error')}")
        self.assertEqual(job["progress"], 100)

        report = get_job_report(job_id)
        self.assertIsNotNone(report)
        self.assertEqual(report["ingredient_count"], len(ingredients))
        self.assertEqual(snapshot_stats()["calls"], 1)


if __name__ == "__main__":
    unittest.main()
