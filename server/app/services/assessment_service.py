"""Evidence-aware assessment agent: MediaPipe/OpenCV evidence + reloadable skill.

No external LLM and no invented coaching thresholds. Human reviews are optional,
explicitly provenance-tagged, and conditional on the reviewer's observations.
"""
from collections import Counter
from pathlib import Path
from math import isfinite
import json
import cv2

from app.services.movement_service import analyze_movement, pixel_point
from app.services.bar_tracking_service import track_bar_path

# app/services/assessment_service.py -> project root / skills
SKILL_PATH = Path(__file__).resolve().parents[3] / "skills" / "squat_rules.json"
RESULTS = ("meets_standard", "does_not_meet_standard", "cannot_assess")
KINDS = {"signed_interval", "verified_observation", "measurement_only", "always_cannot_assess"}


def load_skill(path=SKILL_PATH):
    try:
        skill = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Assessment skill is missing or invalid.") from exc
    rules = skill.get("rules")
    if not isinstance(skill.get("version"), str) or not isinstance(rules, list) or not rules:
        raise RuntimeError("Assessment skill version/rules are invalid.")
    ids = set()
    for rule in rules:
        try:
            rid = rule["id"]
            valid = (rid not in ids and rule["scope"] in {"rep", "set"} and
                     rule["evaluation"]["kind"] in KINDS and
                     isinstance(rule["evaluation"]["requires"], list) and
                     bool(rule["source"]["reference_pages"]) and
                     bool(rule["feedback"]["cannot_assess"]))
            if not valid:
                raise ValueError("Invalid rule")
            ids.add(rid)
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError("Assessment skill rule is invalid.") from exc
    return skill


def number(value):
    return type(value) in (float, int) and isfinite(value)


def interval_result(low, high, operator, boundary):
    """Apply the skill's comparison, not a threshold written into the service."""
    if not all(number(v) for v in (low, high, boundary)) or low > high:
        return "cannot_assess"
    outcomes = {
        ">": (low > boundary, high <= boundary),
        ">=": (low >= boundary, high < boundary),
        "<": (high < boundary, low >= boundary),
        "<=": (high <= boundary, low > boundary),
    }
    if operator not in outcomes:
        return "cannot_assess"
    yes, no = outcomes[operator]
    return RESULTS[0] if yes else RESULTS[1] if no else RESULTS[2]


def evaluate_rule(rule, gates, intervals=None, observations=None):
    config = rule["evaluation"]
    missing = [name for name in config["requires"] if gates.get(name) is not True]
    if config["kind"] in {"measurement_only", "always_cannot_assess"} or missing:
        return "cannot_assess", missing
    if config["kind"] == "signed_interval":
        bounds = (intervals or {}).get(config.get("metric_key"))
        if isinstance(bounds, (list, tuple)) and len(bounds) == 2:
            return interval_result(*bounds, config.get("operator"), config.get("boundary")), missing
    if config["kind"] == "verified_observation":
        value = (observations or {}).get(config.get("observation_key"))
        if value in config.get("meets_values", []):
            return RESULTS[0], missing
        if value in config.get("does_not_meet_values", []):
            return RESULTS[1], missing
    return "cannot_assess", missing


def evidence(key, value, unit, timestamp=None, frame=None, sample=None,
             kind="derived", uncertainty="", provenance="automatic"):
    return {
        "measurement_key": key, "value": value, "unit": unit,
        "timestamp_s": timestamp, "frame_index": frame, "sample_index": sample,
        "observation_type": kind, "uncertainty": uncertainty, "provenance": provenance,
    }


def pose_evidence(rep, key, value, unit):
    return evidence(key, value, unit, rep["bottom_timestamp_s"], sample=rep["bottom_sample"],
                    uncertainty="Derived from estimated 2D joints at requested browser seek time; not exact anatomy or a floor-calibrated measurement.")


def bar_evidence(rep, bar):
    if not bar:
        return [], []
    start, end = rep["start_timestamp_s"], rep["end_timestamp_s"]
    points = [p for p in bar["points"] if start <= p["timestamp_s"] <= end]
    valid = [p for p in points if number(p.get("x")) and number(p.get("y"))]
    if not points:
        return [], []
    coverage = len(valid) / len(points)
    records = [evidence("bar_candidate_coverage", round(coverage, 4), "ratio",
                        timestamp=start, uncertainty="Fraction of decoded frame points present in candidate rep; coverage is not tracking accuracy.")]
    if valid:
        for axis, dimension in (("x", bar["width"]), ("y", bar["height"])):
            hi, lo = max(valid, key=lambda p: p[axis]), min(valid, key=lambda p: p[axis])
            records.append(evidence("bar_image_" + axis + "_range_px",
                                    round((hi[axis]-lo[axis])*(dimension-1), 2), "px",
                                    hi["timestamp_s"], hi["frame_index"],
                                    uncertainty="Observed candidate extrema only, in image coordinates; no stabilization, floor alignment, or physical calibration."))
            records.append(evidence("bar_image_" + axis + "_minimum_px",
                                    round(lo[axis]*(dimension-1), 2), "px",
                                    lo["timestamp_s"], lo["frame_index"],
                                    kind="image_observed",
                                    uncertainty="Image-match candidate; not ground truth."))
    return records, points


def read_bands(review, height):
    def band(key):
        value = review.get(key)
        if (not isinstance(value, list) or len(value) != 2 or
            not all(number(v) for v in value) or not 0 <= value[0] < value[1] <= height-1):
            raise ValueError(f"{key} must contain two ordered image-y bounds in pixels.")
        return value
    return band("hip_crease_y_range_px"), band("patella_top_y_range_px")


def check_frame(review, rep, fps, total):
    i = review.get("frame_index")
    if type(i) is not int or not 0 <= i < total:
        raise ValueError("Review frame_index is outside the decoded video.")
    t = i / fps
    if not rep["start_timestamp_s"]-0.0001 <= t <= rep["end_timestamp_s"]+0.0001:
        raise ValueError("Manual review frame must be inside the selected rep candidate.")
    return i, round(t, 4)


def depth_review(review, rep, meta):
    i, t = check_frame(review, rep, meta["fps"], meta["total_frames"])
    hip, patella = read_bands(review, meta["height"])
    low, high = hip[0] - patella[1], hip[1] - patella[0]
    gates = {
        "valid_side_view": review.get("side_view_confirmed") is True,
        "level_or_rectified_floor": review.get("level_floor_confirmed") is True,
        "reliable_bottom_frame": review.get("bottom_confirmed") is True,
        "anatomical_depth_landmarks_or_validated_proxy": review.get("landmarks_confirmed") is True,
        "usable_error_bound": review.get("bands_confirmed") is True,
    }
    e = evidence("depth_margin_px", {"lower": round(low, 2), "upper": round(high, 2)},
                 "px", t, i, kind="derived",
                 uncertainty="Interval from reviewer-marked plausible hip-crease and patella-top y bands. Conditional on their accuracy and level image; not a calibrated statistical confidence interval.",
                 provenance="manual_review")
    e["inputs"] = {"hip_crease_y_range_px": hip, "patella_top_y_range_px": patella}
    return [e], gates, {"depth_margin_px": (low, high)}


def qualitative_review(review, rule, rep, meta, bar, bar_points):
    i, t = check_frame(review, rep, meta["fps"], meta["total_frames"])
    # Supported human review paths only: full-rep bar path and visible foot contact.
    common = {"valid_side_view": review.get("side_view_confirmed") is True,
              "verified_visual_observation": review.get("visual_observation_confirmed") is True,
              "reliable_rep_coverage": review.get("whole_rep_reviewed") is True}
    if rule["id"] == "SQ02":
        common.update({
            "level_or_rectified_floor": review.get("level_floor_confirmed") is True,
            "stable_camera_or_validated_stabilization": review.get("stable_camera_confirmed") is True,
            "direct_bar_tracking": bool(bar and bar_points and
                all(number(p.get("x")) and number(p.get("y")) for p in bar_points)
                and review.get("hub_path_confirmed") is True),
        })
    elif rule["id"] == "SQ05":
        common.update({
            "visible_heel_and_forefoot": review.get("heel_forefoot_visible") is True,
            "visible_ground_contact": review.get("ground_contact_visible") is True,
        })
    key = rule["evaluation"].get("observation_key")
    value = review.get("observation")
    allowed = rule["evaluation"].get("meets_values", []) + rule["evaluation"].get("does_not_meet_values", [])
    if value not in allowed:
        raise ValueError(f"Unsupported manual observation for {rule['id']}.")
    record = evidence(key, value, None, t, i, kind="image_observed",
                      uncertainty="Human visual review of the candidate rep, not an automated classification; hidden anatomy/contact and reviewer error remain possible.",
                      provenance="manual_review")
    return [record], common, {key: value}


def assessment_from_evidence(pose, bar, meta, reviews=None, *, skill_path=SKILL_PATH):
    skill = load_skill(skill_path)
    movement = analyze_movement(pose)
    reps = movement["repetitions"]
    if reviews is None:
        reviews = []
    if not isinstance(reviews, list) or len(reviews) > 100:
        raise ValueError("Expected a list of at most 100 manual reviews.")
    review_map = {}
    rep_ids = {r["rep_id"] for r in reps}
    supported_review_ids = {"SQ01", "SQ02", "SQ05"}
    for review in reviews:
        if (not isinstance(review, dict) or type(review.get("rep_id")) is not int or
            review.get("rep_id") not in rep_ids or review.get("rule_id") not in supported_review_ids):
            raise ValueError("Review must refer to a detected rep and SQ01, SQ02 or SQ05.")
        key = (review["rep_id"], review["rule_id"])
        if key in review_map:
            raise ValueError("Duplicate manual review.")
        review_map[key] = review

    findings = []
    for rep in [*reps, None]:
        rid = rep["rep_id"] if rep else None
        path_records, path_points = bar_evidence(rep, bar) if rep else ([], [])
        for rule in skill["rules"]:
            if rule["scope"] != ("rep" if rep else "set"):
                continue
            rule_id = rule["id"]
            gates, intervals, observations, records = {}, {}, {}, []
            if rep:
                measurements = {
                    "SQ01": [("hip_knee_center_delta_px", "bottom_hip_knee_center_delta_px", "px")],
                    "SQ04": [
                        ("knee_angle_deg", "bottom_knee_angle_deg", "degree"),
                        ("hip_angle_proxy_deg", "bottom_hip_angle_proxy_deg", "degree"),
                        ("torso_to_image_horizontal_deg", "bottom_torso_to_image_horizontal_deg", "degree"),
                    ],
                    "SQ07": [("torso_to_image_horizontal_deg", "bottom_torso_to_image_horizontal_deg", "degree")],
                }
                for name, field, unit in measurements.get(rule_id, []):
                    if number(rep.get(field)):
                        records.append(pose_evidence(rep, name, rep[field], unit))
                if rule_id == "SQ02":
                    records.extend(path_records)
                if rule_id in {"SQ03", "SQ12"}:
                    f = pose["frames"][rep["bottom_sample"]]
                    side = movement["selected_side"]
                    heel = pixel_point(f, side, "heel", pose["width"], pose["height"])
                    toe = pixel_point(f, side, "foot_index", pose["width"], pose["height"])
                    knee = pixel_point(f, side, "knee", pose["width"], pose["height"])
                    if rule_id == "SQ12" and knee and toe:
                        records.append(pose_evidence(rep, "knee_minus_pose_foot_index_image_x_px", round(knee[0]-toe[0], 2), "px"))
                    if rule_id == "SQ03" and heel and toe and bar:
                        pts = [p for p in path_points if number(p.get("x"))]
                        if pts:
                            p = min(pts, key=lambda p: abs(p["timestamp_s"]-rep["bottom_timestamp_s"]))
                            if abs(p["timestamp_s"]-rep["bottom_timestamp_s"]) <= 1/bar["fps"]:
                                offset = p["x"]*(bar["width"]-1) - (heel[0]+toe[0])/2
                                records.append(evidence("bar_minus_estimated_foot_midpoint_image_x_px", round(offset, 2), "px",
                                    p["timestamp_s"], p["frame_index"], rep["bottom_sample"],
                                    uncertainty="Mixed bar image match and pose-estimated heel/foot-index midpoint, not true shoe sole midpoint. Approximate time alignment; load and facing context unknown."))
                if rule_id == "SQ15":
                    records.append(evidence("candidate_rep_duration_s", rep["duration_s"], "s",
                        rep["end_timestamp_s"], sample=rep["end_sample"],
                        uncertainty="Estimated cycle duration, not measured bottom dwell."))

                review = review_map.get((rid, rule_id))
                if review:
                    if rule_id == "SQ01":
                        extra, gates, intervals = depth_review(review, rep, meta)
                    else:
                        extra, gates, observations = qualitative_review(review, rule, rep, meta, bar, path_points)
                    records.extend(extra)

            result, missing = evaluate_rule(rule, gates, intervals, observations)
            feedback = rule["feedback"].get(result, rule["feedback"]["cannot_assess"])
            if result != "cannot_assess":
                explanation = "Conditional on the explicit human review; the configured document criterion supports this result."
            elif rule["evaluation"]["kind"] == "measurement_only":
                explanation = "The document describes this measurement but does not define a universal pass/fail cutoff."
            elif rule["evaluation"]["kind"] == "always_cannot_assess":
                explanation = "Required view, anatomical detail or measurement is not supported by this pipeline."
            elif missing:
                explanation = "Insufficient verified evidence: " + ", ".join(missing).replace("_", " ") + "."
            else:
                explanation = "Evidence does not establish a result under the configured rule."
            findings.append({
                "rep_id": rid, "rule_id": rule_id, "rule_name": rule["name"],
                "skill_version": skill["version"], "source": rule["source"],
                "standard": rule["standard"], "side_view_assessability": rule["side_view_assessability"],
                "result": result, "evidence": records, "explanation": explanation,
                "feedback": feedback, "uncertainty": rule["limitations"],
                "missing_evidence_gates": missing,
                "review_provenance": "manual_review" if (rid, rule_id) in review_map else "automatic",
            })

    counts = Counter(f["result"] for f in findings)
    return {
        "skill_id": skill["skill_id"], "skill_version": skill["version"],
        "method": "AI pose perception + image bar tracking + deterministic document skill",
        "summary": {"rep_candidate_count": len(reps), "finding_count": len(findings),
                    **{k: counts[k] for k in RESULTS},
                    "manual_review_count": len(review_map),
                    "note": "Unknown findings are not failures. Candidate reps, poses and bar matches are estimates; no safety score."},
        "video_metadata": meta, "movement": movement, "bar_path": bar,
        "findings": findings,
    }


def assess_video(video_path, payload, *, skill_path=SKILL_PATH):
    if not isinstance(payload, dict) or not isinstance(payload.get("pose_analysis"), dict):
        raise ValueError("pose_analysis is required.")
    pose = payload["pose_analysis"]
    cap = cv2.VideoCapture(str(video_path))
    try:
        ok, frame = cap.read()
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if not ok or not number(fps) or fps <= 0 or total <= 0:
            raise ValueError("Cannot read video metadata.")
        height, width = frame.shape[:2]
    finally:
        cap.release()
    duration = total/fps
    if (pose.get("width") != width or pose.get("height") != height or
        not number(pose.get("duration")) or abs(pose["duration"]-duration) > max(.25, 2/fps)):
        raise ValueError("Pose analysis dimensions/duration do not match the uploaded video. Check that both use the same video.")
    meta = {"width": width, "height": height, "fps": fps, "total_frames": total,
            "duration_s": round(duration, 4),
            "timing_note": "Frame timestamps use reported FPS; browser pose timestamps are requested seek times. Matching metadata does not prove identity."}
    seed = payload.get("bar_seed")
    bar = None
    bar_error = None
    if seed is not None:
        if not isinstance(seed, dict) or not all(number(seed.get(k)) for k in ("x", "y")):
            raise ValueError("bar_seed must contain normalized numeric x and y.")
        if not all(0 <= seed[k] <= 1 for k in ("x", "y")):
            raise ValueError("bar_seed coordinates must be in [0, 1].")
        try:
            bar = track_bar_path(video_path, seed["x"], seed["y"])
            # Use decoded frame count rather than container count when tracking was done.
            meta["total_frames"] = bar["total_frames"]
        except ValueError as exc:
            # Poor seed/framing must not prevent the available pose evidence being returned.
            bar_error = str(exc)
    result = assessment_from_evidence(pose, bar, meta, payload.get("reviews"), skill_path=skill_path)
    result["bar_tracking_error"] = bar_error
    return result
