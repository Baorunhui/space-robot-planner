import copy
import json
import unittest
from pathlib import Path

from constraint_engine.arm_scheduler import InputError, plan_task


SAMPLE = Path(__file__).parent / "data/constraint_t01.json"


def example():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


class ConstraintEngineTests(unittest.TestCase):
    def test_full_arm_chain_is_conditional_and_commands_are_expanded(self):
        result = plan_task(example())
        self.assertEqual(result["status"], "conditional", result.get("issues"))
        self.assertEqual(result["task_id"], "T01-demo")
        self.assertEqual(len(result["events"]), 9)
        self.assertEqual(result["expected_final_state"]["base_adapter"], "WA")
        self.assertEqual(result["expected_final_state"]["configuration"], "WA常态构型")
        self.assertEqual(result["events"][4]["send_time"], "2026-09-20T10:02:00+08:00")
        self.assertTrue(result["events"][5]["guard"].startswith("telemetry:e05"))
        self.assertEqual(result["events"][7]["guard"], result["events"][5]["guard"])
        self.assertGreaterEqual(result["events"][5]["send_time"], result["events"][4]["execute_end"])
        self.assertTrue(any(row["execute_time"] > "2026-09-20T10:02:30+08:00" for row in result["commands"]))
        self.assertTrue(any(row["field"] == "execute_start" for row in result["adjustments"]))
        self.assertTrue(any(row["field"] == "send_time" for row in result["adjustments"]))

    def test_release_before_switch_check_is_rejected(self):
        request = example()
        request["events"][4], request["events"][5] = request["events"][5], request["events"][4]
        result = plan_task(request)
        self.assertEqual(result["status"], "conflict")
        self.assertEqual(result["issues"][0]["code"], "SWITCH_CHECK_REQUIRED")

    def test_nonadjacent_configuration_is_rejected(self):
        request = example()
        request["events"][6]["params"]["configuration"] = "WB常态构型"
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "INVALID_CONFIGURATION_EDGE")

    def test_incomplete_chain_does_not_satisfy_goal(self):
        request = example()
        request["events"] = request["events"][:2]
        result = plan_task(request)
        self.assertEqual(result["status"], "conflict")
        self.assertEqual(result["issues"][0]["code"], "GOAL_NOT_REACHED")

    def test_visual_servo_requires_initialization(self):
        request = example()
        request["events"].pop(0)
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "VISUAL_NOT_INITIALIZED")

    def test_realtime_needs_matching_uplink_and_feedback(self):
        request = example()
        request["feedback_windows"] = []
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "NO_REALTIME_SLOT")

    def test_uplink_exact_fit_is_allowed(self):
        request = example()
        request["events"] = request["events"][:2]
        request.pop("goal_state")
        request["uplink_windows"] = [{"start": "2026-09-20T10:00:00+08:00", "end": "2026-09-20T10:00:02+08:00"}]
        result = plan_task(request)
        self.assertEqual(result["status"], "feasible", result.get("issues"))
        self.assertEqual(result["events"][1]["send_time"], "2026-09-20T10:00:01+08:00")

    def test_unknown_event_is_not_executed(self):
        request = example()
        request["events"][0]["type"] = "__import__('os').system('whoami')"
        with self.assertRaises(InputError):
            plan_task(request)

    def test_bad_timezone_mix_is_rejected(self):
        request = example()
        request["events"][0]["preferred_send"] = "2026-09-20T10:00:00"
        with self.assertRaises(InputError):
            plan_task(request)


if __name__ == "__main__":
    unittest.main()
