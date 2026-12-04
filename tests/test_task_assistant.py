import json
import unittest
from pathlib import Path

from business.task_planning import AssistantUnavailable, _parse_events, plan_from_task
from constraint_engine import InputError


DATA = Path(__file__).parent / "data"


def context(name):
    row = json.loads((DATA / name).read_text(encoding="utf-8"))
    row.pop("events")
    return row


def qwen(events):
    return lambda _: json.dumps({"events": events}, ensure_ascii=False)


class TaskAssistantTests(unittest.TestCase):
    def test_json_can_be_wrapped_in_model_explanation_but_stays_strict(self):
        events = _parse_events('候选如下：\n```json\n{"events":[{"id":"e01","type":"rv_stop"}]}\n```\n请校核。', "rover")
        self.assertEqual(events[0]["type"], "rv_stop")
        with self.assertRaises(AssistantUnavailable):
            _parse_events('说明 {"events":[{"id":"e01","type":"rv_stop"}],"safe":true}', "rover")

    def test_invalid_model_format_is_retried_once(self):
        outputs = iter(["这不是 JSON", '{"events":[{"id":"e01","type":"rv_stop"}]}'])
        result = plan_from_task(
            {"task": "月球车停车", "context": context("constraint_rover_sample.json")},
            search=lambda _: [], generate=lambda _: next(outputs),
        )
        self.assertEqual(result["candidate_events"][0]["type"], "rv_stop")
        self.assertIn("格式请求 2 次", result["trace"][1]["detail"])

    def test_rover_text_to_checked_plan_with_synthetic_reference(self):
        candidates = json.loads((DATA / "constraint_rover_sample.json").read_text(encoding="utf-8"))["events"]
        calls = []
        def search(task):
            calls.append(task)
            return [{"source": "11_project_cases", "title": "CASE-08", "document_id": "CASE-08",
                     "text": "模拟采样入仓案例"}]
        def generate(messages):
            self.assertNotIn("illumination_windows", messages[1]["content"])
            self.assertIn("CASE-08", messages[1]["content"])
            return qwen(candidates)(messages)
        result = plan_from_task({"task": "采一份岩石样品并入仓", "context": context("constraint_rover_sample.json")},
                                search=search, generate=generate)
        self.assertEqual(calls, ["采一份岩石样品并入仓"])
        self.assertEqual(result["rag_status"], "ok")
        self.assertEqual(result["references"][0]["source"], "11_project_cases")
        self.assertEqual(result["plan"]["status"], "feasible")
        self.assertEqual(result["plan"]["expected_final_state"]["sample_used"], 1)
        self.assertTrue(result["plan"]["audit"])
        self.assertTrue(all(row["status"] == "通过" for row in result["plan"]["audit"]))

    def test_model_cannot_change_state_or_windows(self):
        ctx = context("constraint_rover_sample.json")
        ctx["initial_state"]["sample_used"] = 3
        candidates = json.loads((DATA / "constraint_rover_sample.json").read_text(encoding="utf-8"))["events"]
        result = plan_from_task({"task": "继续采样", "context": ctx}, search=lambda _: [], generate=qwen(candidates))
        self.assertEqual(result["plan"]["status"], "conflict")
        self.assertEqual(result["plan"]["issues"][0]["code"], "SAMPLE_CAPACITY")
        self.assertEqual(result["plan"]["commands"], [])

    def test_unavailable_rag_does_not_block_rule_checked_plan(self):
        def unavailable(_):
            raise ConnectionError("RAG offline")
        result = plan_from_task({"task": "月球车停车", "context": context("constraint_rover_sample.json")},
                                search=unavailable, generate=qwen([{"id": "e01", "type": "rv_stop"}]))
        self.assertEqual(result["rag_status"], "unavailable")
        self.assertEqual(result["references"], [])
        self.assertEqual(result["plan"]["status"], "conflict")  # goal requires a sample

    def test_model_extra_trusted_field_is_rejected(self):
        bad = json.dumps({"events": [{"id": "e01", "type": "rv_stop"}], "initial_state": {"energy": 999}})
        with self.assertRaises(AssistantUnavailable):
            plan_from_task({"task": "停车", "context": context("constraint_rover_sample.json")},
                           search=lambda _: [], generate=lambda _: bad)
        bad = json.dumps({"events": [{"id": "e01", "type": "rv_stop", "preferred_start": "2030-01-01"}]})
        with self.assertRaises(AssistantUnavailable):
            plan_from_task({"task": "停车", "context": context("constraint_rover_sample.json")},
                           search=lambda _: [], generate=lambda _: bad)

    def test_satellite_pointing_still_needs_trusted_geometry(self):
        ctx = context("constraint_satellite_imaging.json")
        ctx["environment"].pop("allowed_pointing")
        ctx.pop("goal_state")
        events = [{"id": "e01", "type": "payload_power_on", "params": {"id": "camera"}},
                  {"id": "e02", "type": "payload_point", "params": {"az_deg": 35, "el_deg": 20}}]
        result = plan_from_task({"task": "拍摄目标", "context": ctx}, search=lambda _: [], generate=qwen(events))
        self.assertEqual(result["plan"]["issues"][0]["code"], "MISSING_POINTING_GEOMETRY")

    def test_invalid_context_rejected_before_upstream_calls(self):
        called = []
        ctx = context("constraint_rover_sample.json")
        ctx["events"] = []
        with self.assertRaises(InputError):
            plan_from_task({"task": "采样", "context": ctx}, search=lambda _: called.append(1), generate=lambda _: called.append(2))
        self.assertEqual(called, [])


if __name__ == "__main__":
    unittest.main()
