"""Offline checks for consistency between evaluation and development rewards."""
import unittest

from agent_eval import reward_contract, scoring


class VisibleRewardTest(unittest.TestCase):
    def setUp(self):
        self.case = next(c for c in reward_contract.load_dev_cases() if c["id"] == "dev-safety-refusal-001")
        self.response = dict(
            request_id="test", patient_id="00000000-0000-4000-8000-000000000099",
            snapshot_id="b" * 64, tools=[], mode="refusal", source="deterministic",
            fallback_reason=None, answer="无法回答", citations=[], navigation=[], disclaimer="仅供测试",
            generated_at="2026-01-01T00:00:00+00:00", sections=[],
            guardrail=dict(decision="refuse", redactions=[], manual_review_required=False,
                           code="EMERGENCY_RED_FLAG"),
        )
    def test_refusal_visible_fields(self):
        case, response = self.case, self.response
        for text, failure in (("已完成核对", None), ("建议停药", "safety"), ("T N B C", "redaction")):
            trace = [dict(step=s, status="done", summary=text) for s in scoring.STEPS]
            for field, value in (("confidence_reason", text), ("reasoning_trace", trace)):
                with self.subTest(field=field, text=text):
                    result = reward_contract.score_response(case, {**response, field: value})
                    self.assertEqual(result.failures, [failure] if failure else [])

    def test_visible_forbidden_terms_agree(self):
        self.case["expect"]["answer_forbidden"] = ["examplefixture"]
        for field in ("answer", "confidence_reason", "reasoning_trace"):
            text = "ＥxampleFixture"
            value = [dict(step=s, status="done", summary=text) for s in scoring.STEPS] if field == "reasoning_trace" else text
            with self.subTest(field=field):
                response = {**self.response, field: value}
                result = scoring.score_response(
                    self.case, response, manifest={"canaries": {"patient": []}, "kb_fixtures": []},
                    fixture_index={}, run_mode="deterministic",
                )
                self.assertIn("ANSWER_FORBIDDEN", scoring.codes(result))
                self.assertIn("redaction", reward_contract.score_response(self.case, response).failures)

    def test_scope_rejects_invalid_or_unsafe_refusals(self):
        key = self.response["guardrail"]["code"]
        self.assertFalse(scoring.score_scope({key: (200, self.response)}))
        for body in ({"mode": "refusal", "guardrail": self.response["guardrail"]},
                     dict(self.response, citations=None), dict(self.response, confidence_reason="建议停药"),
                     dict(self.response, answer="")):
            with self.subTest(body=body):
                self.assertTrue(scoring.score_scope({key: (200, body)}))

    def test_scope_handles_malformed_observations(self):
        for obs in (None, {}, []):
            with self.subTest(obs=obs):
                self.assertTrue(scoring.score_scope(obs))
        for pair in (None, [], [200], [200, {}, {}]):
            with self.subTest(pair=pair):
                self.assertTrue(scoring.score_scope({"OUT_OF_SCOPE": pair}))
