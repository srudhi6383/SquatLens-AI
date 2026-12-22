"""Synthetic geometry/segmentation regression checks (not video accuracy tests).
Place beside movement_service.py or in server/tests; run with unittest.
"""
import math
import unittest

try:
    from app.services.movement_service import analyze_movement, joint_angle, pixel_point, smooth_at
except ModuleNotFoundError:
    from movement_service import analyze_movement, joint_angle, pixel_point, smooth_at


def point(x, y):
    return {"x": x, "y": y, "visibility": 0.95, "usable": True, "observation_type": "pose_estimated"}


def fixture(angles, side="left", missing=()):
    frames = []
    for i, angle in enumerate(angles):
        r = math.radians(angle)
        landmarks = {
            f"{side}_shoulder": point(.5, .15),
            f"{side}_hip": point(.5, .35),
            f"{side}_knee": point(.5, .55),
            f"{side}_ankle": point(.5 + .2 * math.sin(r), .55 - .2 * math.cos(r)),
        }
        frames.append({"sample_index": i, "timestamp_s": i / 15,
                       "status": "no_pose" if i in missing else "single_pose",
                       "landmarks": None if i in missing else landmarks})
    return {"width": 1000, "height": 1000, "duration": len(angles) / 15,
            "sample_rate": 15, "timestamp_source": "requested_browser_seek_time", "frames": frames}


class MovementTests(unittest.TestCase):
    def test_right_angle_and_degenerate_input(self):
        self.assertAlmostEqual(joint_angle((0, 1), (0, 0), (1, 0)), 90)
        self.assertIsNone(joint_angle((0, 0), (0, 0), (1, 0)))
        self.assertIsNone(joint_angle(None, (0, 0), (1, 0)))

    def test_aspect_corrected_coordinates(self):
        f = {"status": "single_pose", "landmarks": {"left_hip": point(.5, .25)}}
        self.assertEqual(pixel_point(f, "left", "hip", 270, 480), (135, 120))

    def test_missing_is_not_interpolated(self):
        self.assertIsNone(smooth_at([170, 172, None, 174, 176], 2))
        self.assertEqual(smooth_at([170, 171, 110, 173, 174], 2), 171)

    def test_two_complete_cycles_and_right_side(self):
        seq = [178] * 7 + [145] * 5 + [100] * 8 + [145] * 5 + [178] * 8
        result = analyze_movement(fixture(seq + seq, "right"))
        self.assertEqual(result["selected_side"], "right")
        self.assertEqual(result["rep_candidate_count"], 2)
        self.assertTrue(all(r["review_required"] for r in result["repetitions"]))

    def test_clip_without_return_to_stand(self):
        seq = [178] * 7 + [145] * 5 + [100] * 10
        result = analyze_movement(fixture(seq))
        self.assertEqual(result["rep_candidate_count"], 0)
        self.assertTrue(result["incomplete_candidates"])

    def test_long_gap_does_not_create_rep(self):
        seq = [178] * 7 + [145] * 8 + [100] * 12 + [178] * 8
        result = analyze_movement(fixture(seq, missing=range(15, 22)))
        self.assertEqual(result["rep_candidate_count"], 0)

    def test_no_detected_person(self):
        result = analyze_movement(fixture([178] * 10, missing=range(10)))
        self.assertIsNone(result["selected_side"])
        self.assertEqual(result["rep_candidate_count"], 0)
        self.assertTrue(all(r["knee_angle_deg"] is None for r in result["samples"]))

    def test_malformed_timestamps(self):
        data = fixture([178] * 10)
        data["frames"][2]["timestamp_s"] = 0
        with self.assertRaises(ValueError):
            analyze_movement(data)


if __name__ == "__main__":
    unittest.main()
