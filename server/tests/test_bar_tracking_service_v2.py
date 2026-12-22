import unittest
import tempfile
from pathlib import Path
import cv2
import numpy as np
from app.services.bar_tracking_service import HubTracker, track_bar_path, seed_frame


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(11)
        self.patch = self.rng.integers(20, 250, (25, 25), dtype=np.uint8)

    def frame(self, *centers):
        frame = np.full((200, 240), 15, dtype=np.uint8)
        for x, y in centers:
            frame[y-12:y+13, x-12:x+13] = self.patch
        return frame

    def tracker(self):
        return HubTracker(self.frame((120, 100)), 120/239, 100/199, 0.06)

    def test_translation(self):
        tracker = self.tracker()
        for center in [(123, 104), (126, 108), (129, 112)]:
            point, score, status = tracker.update(self.frame(center))
            self.assertEqual(point, center)
            self.assertGreater(score, 0.99)
            self.assertEqual(status, "template_match")

    def test_flat_seed_rejected(self):
        with self.assertRaises(ValueError):
            HubTracker(self.frame(), .5, .5)

    def test_edge_rejected(self):
        with self.assertRaises(ValueError):
            HubTracker(self.frame(), 0, 0)

    def test_ambiguous_match_rejected(self):
        tracker = self.tracker()
        tracker.search = 36
        point, _, status = tracker.update(self.frame((94, 100), (146, 100)))
        self.assertIsNone(point)
        self.assertEqual(status, "ambiguous_match")

    def test_weak_match_gap_and_recovery(self):
        tracker = self.tracker()
        point, _, status = tracker.update(self.frame())
        self.assertIsNone(point)
        self.assertEqual(status, "weak_match")
        point, _, _ = tracker.update(self.frame((124, 107)))
        self.assertEqual(point, (124, 107))

    def test_stops_after_five_missing_frames(self):
        tracker = self.tracker()
        for _ in range(5):
            self.assertIsNone(tracker.update(self.frame())[0])
        self.assertEqual(tracker.update(self.frame((120, 100)))[2], "tracking_lost")

    def test_gradual_appearance_change(self):
        rng = np.random.default_rng(123)
        first = rng.integers(0, 256, (25, 25), dtype=np.uint8)
        second = rng.integers(0, 256, (25, 25), dtype=np.uint8)

        def morph(a, x):
            frame = self.frame()
            frame[88:113, x-12:x+13] = ((1-a)*first+a*second).astype(np.uint8)
            return frame

        tracker = HubTracker(morph(0, 120), 120/239, 100/199, .06)
        statuses = []
        for i in range(1, 21):
            point, _, status = tracker.update(morph(i/20, 120+i))
            self.assertEqual(point, (120+i, 100))
            statuses.append(status)
        self.assertIn("adaptive_match", statuses)
        np.testing.assert_array_equal(tracker.template, first)

    def test_video_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "synthetic.avi"
            writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 30, (240, 200))
            if not writer.isOpened():
                self.skipTest("MJPG encoder unavailable")
            for i in range(8):
                writer.write(cv2.cvtColor(self.frame((120+i, 100+i)), cv2.COLOR_GRAY2BGR))
            writer.release()
            self.assertTrue(seed_frame(path).startswith(b"\x89PNG"))
            result = track_bar_path(path, 120/239, 100/199, .06)
            self.assertEqual(result["total_frames"], 8)
            self.assertEqual(result["tracked_frames"], 7)
            self.assertEqual(result["points"][0]["status"], "manual_seed")
            self.assertIsNone(result["points"][0]["match_score"])
            self.assertAlmostEqual(result["points"][-1]["x"] * 239, 127, delta=1)
            self.assertTrue(result["review_required"])


if __name__ == "__main__":
    unittest.main()
