"""Tests for the Gemini Vision OCR service and its wiring into the workflow.

No network and no real Gemini calls: the single Vision request is stubbed with
canned JSON, and the downstream graph reuses the fake LLM / fake research from
``tests.test_workflow`` so the whole image → research → safety path is exercised.

Run with:
    python -m unittest discover -s tests -t .
"""

import json
import unittest
from unittest import mock

from services import gemini_limiter
from services import ocr_service
from services.gemini_limiter import reset_stats, snapshot_stats
from services.ingredient_normalizer import normalize_ingredients
from tests.test_workflow import _FakeLLM, _patch_llm, _patch_research, _safety_reply


LABEL_JSON = {
    "product_name": "CeraVe Moisturising Cream",
    "ingredients_text": "AQUA, GLYCERIN, CETEARYL ALCOHOL, NIACINAMIDE, PHENOXYETHANOL",
    "ingredients": ["AQUA", "GLYCERIN", "CETEARYL ALCOHOL", "NIACINAMIDE", "PHENOXYETHANOL"],
    "other_detected_text": "50 ml",
    "ocr_confidence": "high",
    "warnings": [],
}


class _FakeVisionResponse:
    def __init__(self, text):
        self.text = text


def _stub_vision(text):
    """Replace the single Gemini Vision request with a canned response."""
    return mock.patch.object(ocr_service, "_generate", return_value=_FakeVisionResponse(text))


class OcrServiceTests(unittest.TestCase):
    def setUp(self):
        reset_stats()

    def test_structured_result_parsed_with_one_call(self):
        with _stub_vision(json.dumps(LABEL_JSON)):
            result = ocr_service.extract_label_from_image(b"\xff\xd8\xff\xe0", "image/jpeg")
        self.assertEqual(result["ingredients"], LABEL_JSON["ingredients"])
        self.assertEqual(result["product_name"], LABEL_JSON["product_name"])
        self.assertEqual(result["ocr_confidence"], "high")
        self.assertEqual(result["warnings"], [])
        # ONE image-processing request for the whole label.
        self.assertEqual(snapshot_stats()["calls"], 1)

    def test_malformed_json_degrades_without_crashing(self):
        with _stub_vision("I could not read this label."):
            result = ocr_service.extract_label_from_image(b"bytes", "image/png")
        self.assertEqual(result["ingredients"], [])
        self.assertEqual(result["ocr_confidence"], "low")
        self.assertTrue(result["warnings"])

    def test_fenced_json_and_confidence_case_normalised(self):
        payload = "```json\n" + json.dumps({**LABEL_JSON, "ocr_confidence": "MEDIUM"}) + "\n```"
        with _stub_vision(payload):
            result = ocr_service.extract_label_from_image(b"bytes", "image/jpeg")
        self.assertEqual(result["ocr_confidence"], "medium")
        self.assertEqual(len(result["ingredients"]), 5)

    def test_accepts_jpg_alias_png_and_webp(self):
        for mime in ("image/jpg", "image/png", "image/webp"):
            with _stub_vision(json.dumps(LABEL_JSON)):
                result = ocr_service.extract_label_from_image(b"bytes", mime)
            self.assertEqual(len(result["ingredients"]), 5)

    def test_rejects_unsupported_and_empty(self):
        with self.assertRaises(ValueError):
            ocr_service.extract_label_from_image(b"bytes", "application/pdf")
        with self.assertRaises(ValueError):
            ocr_service.extract_label_from_image(b"", "image/png")

    def test_free_text_only_is_split_into_ingredients(self):
        data = {"ingredients_text": "Aqua, Glycerin, Sodium Chloride", "ocr_confidence": "low"}
        with _stub_vision(json.dumps(data)):
            result = ocr_service.extract_label_from_image(b"bytes", "image/jpeg")
        self.assertEqual(result["ingredients"], ["Aqua", "Glycerin", "Sodium Chloride"])

    def test_no_hallucination_when_no_list_visible(self):
        data = {
            **LABEL_JSON,
            "ingredients": [],
            "ingredients_text": "",
            "warnings": ["no ingredient list visible"],
        }
        with _stub_vision(json.dumps(data)):
            result = ocr_service.extract_label_from_image(b"bytes", "image/jpeg")
        self.assertEqual(result["ingredients"], [])
        self.assertEqual(result["warnings"], ["no ingredient list visible"])


class OcrToWorkflowTests(unittest.TestCase):
    """The extracted list must reach the Research and Safety agents intact."""

    def setUp(self):
        self._orig_limiter = gemini_limiter.limiter
        gemini_limiter.limiter = gemini_limiter.SlidingWindowLimiter(
            max_calls=10_000, period_seconds=60.0, max_concurrent=4
        )
        reset_stats()

    def tearDown(self):
        gemini_limiter.limiter = self._orig_limiter

    def test_ocr_ingredients_reach_research_and_safety(self):
        from graph.product_graph import run_product_analysis

        with _stub_vision(json.dumps(LABEL_JSON)):
            ocr = ocr_service.extract_label_from_image(b"\xff\xd8\xff", "image/jpeg")

        # Normalise exactly like the API route does.
        ingredients = normalize_ingredients(ocr["ingredients"])
        self.assertEqual(ingredients, LABEL_JSON["ingredients"])

        fake = _FakeLLM(_safety_reply(ingredients))
        pubchem_patch, pubmed_patch = _patch_research()
        with _patch_llm(fake), pubchem_patch, pubmed_patch:
            result = run_product_analysis(
                ingredients, product_name=ocr["product_name"], product_type="cosmetic"
            )

        # Research kept every ingredient, in order.
        researched = [item["name"] for item in result["research"]["ingredients"]]
        self.assertEqual(researched, ingredients)

        # Safety analysed every ingredient, in order.
        safety_names = [item["ingredient"] for item in result["safety"]["ingredients"]]
        self.assertEqual(safety_names, ingredients)

        # Report exposes the full list without truncation.
        report = result["report"]
        self.assertEqual(report["ingredient_count"], len(ingredients))
        self.assertEqual([item["ingredient"] for item in report["ingredient_results"]], ingredients)


if __name__ == "__main__":
    unittest.main()
