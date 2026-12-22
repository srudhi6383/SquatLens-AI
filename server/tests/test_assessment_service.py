"""Synthetic regression tests; not claims of real video or anatomical accuracy."""
import json
import math
from pathlib import Path
import tempfile
import unittest

from app.services.assessment_service import (
    assessment_from_evidence, evaluate_rule, interval_result, load_skill,
)
from app.services.movement_service import analyze_movement


def fixture(no_pose=False):
    angles = [178]*7 + [145]*5 + [100]*8 + [145]*5 + [178]*8
    frames = []
    def point(x, y):
        return {"x": x, "y": y, "visibility": .95, "usable": True}
    for i, angle in enumerate(angles):
        r = math.radians(angle)
        frames.append({"sample_index": i, "timestamp_s": i/15,
                       "status": "no_pose" if no_pose else "single_pose",
                       "landmarks": None if no_pose else {
                           "left_shoulder": point(.5, .15),
                           "left_hip": point(.5, .35),
                           "left_knee": point(.5, .55),
                           "left_ankle": point(.5+.2*math.sin(r), .55-.2*math.cos(r))
                       }})
    pose = {"width": 1000, "height": 1000, "duration": len(angles)/15, "sample_rate": 15,
            "timestamp_source": "requested_browser_seek_time", "frames": frames}
    meta = {"width": 1000, "height": 1000, "fps": 30, "total_frames": len(angles)*2}
    return pose, meta


def depth(pose, hip, patella, confirmed=True):
    rep = analyze_movement(pose)["repetitions"][0]
    return {"rep_id": 1, "rule_id": "SQ01", "frame_index": 2*rep["bottom_sample"],
            "hip_crease_y_range_px": hip, "patella_top_y_range_px": patella,
            "side_view_confirmed": True, "level_floor_confirmed": True,
            "bottom_confirmed": True, "landmarks_confirmed": confirmed, "bands_confirmed": True}


def finding(result, rule, rep=1):
    return next(f for f in result["findings"] if f["rule_id"] == rule and f["rep_id"] == rep)


class AssessmentTests(unittest.TestCase):
    def setUp(self):
        self.pose, self.meta = fixture()
        self.skill = load_skill()
        self.rules = {r["id"]: r for r in self.skill["rules"]}

    def test_intervals_and_strict_equality(self):
        self.assertEqual(interval_result(4, 8, ">", 0), "meets_standard")
        self.assertEqual(interval_result(-4, 0, ">", 0), "does_not_meet_standard")
        self.assertEqual(interval_result(-4, 8, ">", 0), "cannot_assess")

    def test_counts_and_copy_citations(self):
        r = assessment_from_evidence(self.pose, None, self.meta)
        self.assertEqual(r["summary"]["rep_candidate_count"], 1)
        self.assertEqual(r["summary"]["finding_count"], 18)
        self.assertEqual(r["summary"]["cannot_assess"], 18)
        self.assertEqual(finding(r, "SQ01")["source"], self.rules["SQ01"]["source"])
        self.assertIsNone(finding(r, "SQ01")["evidence"][0]["frame_index"])

    def test_verified_positive_depth(self):
        r = assessment_from_evidence(self.pose, None, self.meta, [depth(self.pose, [320, 324], [300, 304])])
        f = finding(r, "SQ01")
        self.assertEqual(f["result"], "meets_standard")
        self.assertEqual(f["evidence"][-1]["value"], {"lower": 16, "upper": 24})
        self.assertEqual(f["review_provenance"], "manual_review")

    def test_verified_negative_depth(self):
        r = assessment_from_evidence(self.pose, None, self.meta, [depth(self.pose, [290, 295], [300, 304])])
        self.assertEqual(finding(r, "SQ01")["result"], "does_not_meet_standard")

    def test_uncertain_depth(self):
        r = assessment_from_evidence(self.pose, None, self.meta, [depth(self.pose, [297, 305], [300, 304])])
        self.assertEqual(finding(r, "SQ01")["result"], "cannot_assess")

    def test_unverified_landmarks_abstain(self):
        r = assessment_from_evidence(self.pose, None, self.meta, [depth(self.pose, [320, 324], [300, 304], False)])
        self.assertEqual(finding(r, "SQ01")["result"], "cannot_assess")
        self.assertIn("anatomical_depth_landmarks_or_validated_proxy", finding(r, "SQ01")["missing_evidence_gates"])

    def test_rule_change_reloads_from_file(self):
        review = depth(self.pose, [320, 324], [300, 304])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"skill.json"
            path.write_text(json.dumps(self.skill), encoding="utf-8")
            first = assessment_from_evidence(self.pose, None, self.meta, [review], skill_path=path)
            self.assertEqual(finding(first, "SQ01")["result"], "meets_standard")
            # Deliberately hypothetical test rule, not the assigned document standard.
            self.skill["version"] = "test-hypothetical"
            self.rules["SQ01"]["evaluation"]["boundary"] = 30
            path.write_text(json.dumps(self.skill), encoding="utf-8")
            second = assessment_from_evidence(self.pose, None, self.meta, [review], skill_path=path)
            self.assertEqual(finding(second, "SQ01")["result"], "does_not_meet_standard")
            self.assertEqual(second["skill_version"], "test-hypothetical")

    def test_no_pose_no_invented_reps(self):
        pose, meta = fixture(True)
        r = assessment_from_evidence(pose, None, meta)
        self.assertEqual(r["summary"]["rep_candidate_count"], 0)
        self.assertEqual(r["summary"]["finding_count"], 2)
        self.assertTrue(all(f["rep_id"] is None for f in r["findings"]))

    def test_manual_foot_observation_and_missing_gate(self):
        rep = analyze_movement(self.pose)["repetitions"][0]
        review = {"rep_id": 1, "rule_id": "SQ05", "frame_index": rep["bottom_sample"]*2,
                  "side_view_confirmed": True, "whole_rep_reviewed": True,
                  "heel_forefoot_visible": True, "ground_contact_visible": True,
                  "visual_observation_confirmed": True, "observation": "visible_foot_remains_flat"}
        r = assessment_from_evidence(self.pose, None, self.meta, [review])
        self.assertEqual(finding(r, "SQ05")["result"], "meets_standard")
        review["ground_contact_visible"] = False
        r = assessment_from_evidence(self.pose, None, self.meta, [review])
        self.assertEqual(finding(r, "SQ05")["result"], "cannot_assess")

    def test_bar_coverage_not_a_verdict(self):
        bar = {"width": 1000, "height": 1000, "fps": 30,
               "points": [{"timestamp_s": i/30, "frame_index": i, "x": .5, "y": .4}
                          for i in range(self.meta["total_frames"])]}
        r = assessment_from_evidence(self.pose, bar, self.meta)
        f = finding(r, "SQ02")
        self.assertEqual(f["result"], "cannot_assess")
        self.assertEqual(f["evidence"][0]["value"], 1.0)

    def test_invalid_review_frame_rejected(self):
        review = depth(self.pose, [320, 324], [300, 304])
        review["frame_index"] = -1
        with self.assertRaises(ValueError):
            assessment_from_evidence(self.pose, None, self.meta, [review])


if __name__ == "__main__":
    unittest.main()
