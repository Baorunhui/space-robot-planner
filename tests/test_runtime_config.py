import copy
import unittest

from business.runtime_config import DEFAULT_TERRAIN, validate_terrain


class TerrainConfigTests(unittest.TestCase):
    def test_default_terrain_is_valid_ten_by_ten_grid(self):
        terrain = validate_terrain(copy.deepcopy(DEFAULT_TERRAIN))
        self.assertEqual((terrain["width"], terrain["height"]), (10, 10))
        self.assertNotIn(terrain["start"], terrain["blocked"])
        self.assertNotIn(terrain["target"], terrain["blocked"])

    def test_start_cannot_be_blocked(self):
        terrain = copy.deepcopy(DEFAULT_TERRAIN)
        terrain["blocked"].append(terrain["start"])
        with self.assertRaisesRegex(ValueError, "起点"):
            validate_terrain(terrain)

    def test_blocked_and_arm_forbidden_cannot_overlap(self):
        terrain = copy.deepcopy(DEFAULT_TERRAIN)
        terrain["arm_forbidden"].append(terrain["blocked"][0])
        with self.assertRaisesRegex(ValueError, "不能重叠"):
            validate_terrain(terrain)

    def test_grid_size_is_fixed_for_the_frontend_editor(self):
        terrain = copy.deepcopy(DEFAULT_TERRAIN)
        terrain["width"] = 5
        with self.assertRaisesRegex(ValueError, "10×10"):
            validate_terrain(terrain)


if __name__ == "__main__":
    unittest.main()
