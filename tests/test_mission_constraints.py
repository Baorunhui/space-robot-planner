import copy
import json
import unittest
from datetime import timedelta
from pathlib import Path

from constraint_engine import InputError, plan_task
from constraint_engine.rules.illumination import REFERENCE_NEW_MOON, SYNODIC_DAYS, approximate_daylight_windows, approximate_sun_altitude_deg


DATA = Path(__file__).parent / "data"


def fixture(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


class MissionConstraintTests(unittest.TestCase):
    def test_sample_chain_updates_held_and_stored_separately(self):
        result = plan_task(fixture("constraint_rover_sample.json"))
        self.assertEqual(result["status"], "feasible", result["issues"])
        self.assertEqual(result["expected_final_state"]["sample_used"], 1)
        self.assertEqual(result["expected_final_state"]["held_sample"], 0)
        self.assertEqual(result["expected_final_state"]["arm"], "stowed")
        self.assertEqual(len(result["commands"]), 24)
        self.assertEqual(len({command["send_time"] for command in result["commands"]}), 24)
        self.assertTrue(all(command["atomic_event"] for command in result["commands"]))
        self.assertTrue(all(command["simulated"] for command in result["commands"]))

    def test_full_sample_container_blocks_sampling_before_command(self):
        request = fixture("constraint_rover_sample.json")
        request["initial_state"]["sample_used"] = 3
        result = plan_task(request)
        self.assertEqual(result["status"], "conflict")
        self.assertEqual(result["issues"][0]["code"], "SAMPLE_CAPACITY")
        self.assertEqual(result["commands"], [])

    def test_satellite_exposure_and_downlink_use_distinct_windows(self):
        result = plan_task(fixture("constraint_satellite_imaging.json"))
        self.assertEqual(result["status"], "feasible", result["issues"])
        expose = result["events"][2]
        downlink = result["events"][4]
        self.assertTrue(expose["execute_start"].startswith("2026-09-20T09:10"))
        self.assertTrue(downlink["execute_start"].startswith("2026-09-20T09:30"))
        self.assertTrue(downlink["send_time"].startswith("2026-09-20T09:00"))
        self.assertEqual(result["expected_final_state"]["downlinked_data"], 1)

    def test_missing_downlink_window_is_conflict(self):
        request = fixture("constraint_satellite_imaging.json")
        request["downlink_windows"] = []
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "NO_DOWNLINK_SLOT")
        self.assertEqual(result["commands"], [])

    def test_realtime_stop_requires_paired_feedback_window(self):
        request = fixture("constraint_rover_sample.json")
        request.pop("goal_state")
        request["events"] = [{"id": "stop", "type": "rv_stop", "mode": "R"}]
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "NO_REALTIME_SLOT")
        request["feedback_windows"] = [{"start": "2026-09-20T10:00:00+08:00", "end": "2026-09-20T10:01:00+08:00"}]
        result = plan_task(request)
        self.assertEqual(result["status"], "feasible", result["issues"])
        self.assertEqual(result["events"][0]["mode"], "R")

    def test_missing_observation_geometry_blocks_exposure(self):
        request = fixture("constraint_satellite_imaging.json")
        request["observation_windows"] = []
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "NO_LIGHT_WINDOW")

    def test_pointing_must_match_trusted_observation_geometry(self):
        request = fixture("constraint_satellite_imaging.json")
        request["events"][1]["params"]["az_deg"] = 90
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "POINTING_MISMATCH")
        request["events"][1]["params"]["az_deg"] = 35
        request["environment"].pop("allowed_pointing")
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "MISSING_POINTING_GEOMETRY")

    def test_navigation_routes_around_blocked_cells_and_serializes_cpu(self):
        request = fixture("constraint_rover_sample.json")
        request.pop("goal_state")
        request["initial_state"]["energy"] = 90
        request["initial_state"]["payloads_on"] = ["camera"]
        request["events"] = [
            {"id": "loc", "type": "rv_localize", "params": {"frame": "map"}},
            {"id": "nav", "type": "rv_nav_to", "params": {"target_cell": [4, 3]},
             "preferred_start": "2026-09-20T10:00:11+08:00"},
            {"id": "vision", "type": "rv_target_lock", "params": {"target": "rock"},
             "preferred_start": "2026-09-20T10:00:11+08:00"},
        ]
        result = plan_task(request)
        self.assertEqual(result["status"], "feasible", result["issues"])
        self.assertEqual(result["expected_final_state"]["position"], [4, 3])
        self.assertNotIn([2, 1], result["events"][1]["path"])
        self.assertNotIn([2, 2], result["events"][1]["path"])
        self.assertTrue(any("75+65>100" in row.get("reason", "") for row in result["adjustments"]))

    def test_explicit_path_through_blocked_cell_is_rejected(self):
        request = fixture("constraint_rover_sample.json")
        request.pop("goal_state")
        request["events"] = [{"id": "drive", "type": "rv_drive", "params": {"path": [[1, 1], [2, 1]]}}]
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "TERRAIN_BLOCKED")

    def test_safe_stow_is_inserted_before_drive(self):
        request = fixture("constraint_rover_sample.json")
        request.pop("goal_state")
        request["initial_state"]["arm"] = "deployed"
        request["events"] = [{"id": "drive", "type": "rv_drive", "params": {"path": [[1, 1], [1, 2]]}}]
        result = plan_task(request)
        self.assertEqual(result["status"], "feasible", result["issues"])
        self.assertEqual(result["events"][0]["type"], "rv_arm_stow")
        self.assertEqual(result["expected_final_state"]["position"], [1, 2])

    def test_stop_is_inserted_before_deploy_when_initially_moving(self):
        request = fixture("constraint_rover_sample.json")
        request.pop("goal_state")
        request["initial_state"]["drive"] = "moving"
        request["events"] = [{"id": "deploy", "type": "rv_arm_deploy"}]
        result = plan_task(request)
        self.assertEqual(result["status"], "feasible", result["issues"])
        self.assertEqual([event["type"] for event in result["events"]], ["rv_stop", "rv_arm_deploy"])

    def test_payload_power_is_inserted_around_visual_arm_work(self):
        request = fixture("constraint_rover_sample.json")
        request.pop("goal_state")
        request["events"] = [
            {"id": "deploy", "type": "rv_arm_deploy"},
            {"id": "lock", "type": "rv_target_lock", "params": {"target": "rock_A"}},
            {"id": "stow", "type": "rv_arm_stow"},
        ]
        result = plan_task(request)
        self.assertEqual(result["status"], "feasible", result["issues"])
        self.assertEqual(
            [event["type"] for event in result["events"]],
            ["rv_arm_deploy", "payload_power_on", "rv_target_lock", "payload_power_off", "rv_arm_stow"],
        )
        self.assertEqual(result["expected_final_state"]["payloads_on"], [])

    def test_power_off_after_auto_stow_repair_is_not_executed_twice(self):
        request = fixture("constraint_rover_sample.json")
        request["events"] = [
            {"id": "e01", "type": "rv_arm_deploy"},
            {"id": "e02", "type": "payload_power_on", "params": {"id": "camera"}},
            {"id": "e03", "type": "rv_target_lock", "params": {"target": "rock_A"}},
            {"id": "e04", "type": "rv_arm_align", "params": {"target": "rock_A"}},
            {"id": "e05", "type": "rv_sample", "params": {"amount": 1}},
            {"id": "e06", "type": "rv_store_sample", "params": {"slot": "slot_1", "amount": 1}},
            {"id": "e07", "type": "rv_arm_stow"},
            {"id": "e08", "type": "payload_power_off", "params": {"id": "camera"}},
        ]
        result = plan_task(request)
        self.assertEqual(result["status"], "feasible", result["issues"])
        self.assertEqual(result["expected_final_state"]["payloads_on"], [])
        self.assertTrue(any(row.get("action") == "skip" for row in result["adjustments"]))

    def test_single_event_exceeding_cpu_cap_is_rejected(self):
        request = fixture("constraint_rover_sample.json")
        request.pop("goal_state")
        request["initial_state"]["compute_capacity"] = 50
        request["initial_state"]["payloads_on"] = ["camera"]
        request["events"] = [{"id": "vision", "type": "rv_target_lock", "params": {"target": "rock"}}]
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "COMPUTE_EXCEEDED")

    def test_data_capacity_blocks_save(self):
        request = fixture("constraint_satellite_imaging.json")
        request.pop("goal_state")
        request["initial_state"].update({"data_capacity": 1, "stored_data": 1})
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "DATA_CAPACITY")

    def test_held_sample_prevents_auto_stow_and_drive(self):
        request = fixture("constraint_rover_sample.json")
        request.pop("goal_state")
        request["initial_state"].update({"arm": "deployed", "held_sample": 1})
        request["events"] = [{"id": "drive", "type": "rv_drive", "params": {"path": [[1, 1], [1, 2]]}}]
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "ARM_NOT_STOWED")

    def test_energy_shortage_waits_for_solar_charge(self):
        request = fixture("constraint_rover_sample.json")
        request.pop("goal_state")
        request["initial_state"]["energy"] = 24
        request["events"] = [
            {"id": "loc", "type": "rv_localize", "params": {"frame": "map"}},
            {"id": "drive", "type": "rv_drive", "params": {"path": [[1, 1], [1, 2]]}},
        ]
        result = plan_task(request)
        self.assertEqual(result["status"], "feasible", result["issues"])
        self.assertGreaterEqual(result["events"][1]["execute_start"], "2026-09-20T10:03:00+08:00")
        self.assertGreaterEqual(result["expected_final_state"]["energy"], 20)

    def test_energy_shortage_without_light_is_not_invented_away(self):
        request = fixture("constraint_rover_sample.json")
        request.pop("goal_state")
        request["initial_state"]["energy"] = 24
        request["illumination_windows"] = []
        request["events"] = [{"id": "drive", "type": "rv_drive", "params": {"path": [[1, 1], [1, 2]]}}]
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "INSUFFICIENT_ENERGY")

    def test_arm_sweep_keepout_is_rejected(self):
        request = fixture("constraint_rover_sample.json")
        request["environment"]["arm_sweeps"]["rock_A"] = [[3, 3]]
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "ARM_KEEP_OUT")

    def test_missing_trusted_sweep_is_rejected(self):
        request = fixture("constraint_rover_sample.json")
        request["environment"]["arm_sweeps"] = {}
        result = plan_task(request)
        self.assertEqual(result["issues"][0]["code"], "MISSING_SWEEP_GEOMETRY")

    def test_unknown_scenario_is_bad_request(self):
        request = fixture("constraint_rover_sample.json")
        request["scenario"] = "moon_mission_2"
        with self.assertRaises(InputError):
            plan_task(request)

    def test_coarse_lunar_day_cycle_and_window_generation(self):
        at_midnight = approximate_sun_altitude_deg(REFERENCE_NEW_MOON, 0, 0)
        at_noon = approximate_sun_altitude_deg(REFERENCE_NEW_MOON + timedelta(days=SYNODIC_DAYS / 2), 0, 0)
        self.assertAlmostEqual(at_noon, 90, places=3)
        self.assertAlmostEqual(at_midnight, -90, places=3)
        windows = approximate_daylight_windows(REFERENCE_NEW_MOON, REFERENCE_NEW_MOON + timedelta(days=30), 0, 0)
        self.assertGreaterEqual(len(windows), 1)
        self.assertGreater(windows[0][0], REFERENCE_NEW_MOON)

    def test_rover_can_generate_demo_illumination_windows_locally(self):
        request = fixture("constraint_rover_sample.json")
        request.pop("goal_state")
        request.pop("illumination_windows")
        noon = REFERENCE_NEW_MOON + timedelta(days=SYNODIC_DAYS / 2)
        end = noon + timedelta(days=1)
        request["start_at"] = noon.isoformat()
        request["uplink_windows"] = [{"start": noon.isoformat(), "end": (noon + timedelta(minutes=1)).isoformat()}]
        request["events"] = [{"id": "lock", "type": "rv_target_lock", "params": {"target": "rock"}}]
        request["initial_state"]["payloads_on"] = ["camera"]
        request["lunar_light"] = {"latitude_deg": 0, "longitude_deg": 0,
                                  "start": noon.isoformat(), "end": end.isoformat()}
        result = plan_task(request)
        self.assertEqual(result["status"], "feasible", result["issues"])


if __name__ == "__main__":
    unittest.main()
