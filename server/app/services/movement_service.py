"""SquatLens movement candidates from browser pose estimates.

All angle thresholds, filters and gap limits are engineering heuristics for
segmentation, NOT document-derived form standards. No safety/form verdicts.
"""
from math import acos, atan2, degrees, hypot, isfinite
from statistics import median

# Prototype segmentation settings; tune against independently checked videos.
STANDING_ANGLE = 160.0
DESCENT_ANGLE = 150.0
MIN_FLEXION_ANGLE = 135.0
STABLE_SAMPLES = 3
MAX_MISSING_SAMPLES = 3
MIN_CYCLE_SECONDS = 0.5
MIN_VISIBILITY = 0.5
OUTLIER_ANGLE_DIFFERENCE = 25.0
SMOOTH_RADIUS = 2  # +/- 2 samples, median filter, no filling missing centers
CORE_JOINTS = ("hip", "knee", "ankle")


def finite_number(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and isfinite(value)


def pixel_point(frame, side, joint, width, height):
    if frame.get("status") != "single_pose":
        return None
    landmarks = frame.get("landmarks")
    if not isinstance(landmarks, dict):
        return None
    point = landmarks.get(f"{side}_{joint}")
    if not isinstance(point, dict) or point.get("usable") is not True:
        return None
    x, y, vis = point.get("x"), point.get("y"), point.get("visibility")
    if not all(finite_number(v) for v in (x, y, vis)):
        return None
    if not (0 <= x < 1 and 0 <= y < 1 and MIN_VISIBILITY <= vis <= 1):
        return None
    # Convert normalized x/y into the same unit using actual aspect ratio.
    return x * width, y * height


def joint_angle(a, b, c):
    """2D included angle at B, degrees; None for unavailable/degenerate input."""
    if any(point is None for point in (a, b, c)):
        return None
    u = a[0] - b[0], a[1] - b[1]
    v = c[0] - b[0], c[1] - b[1]
    denom = hypot(*u) * hypot(*v)
    if denom <= 1e-9:
        return None
    cosine = (u[0] * v[0] + u[1] * v[1]) / denom
    return degrees(acos(max(-1.0, min(1.0, cosine))))


def torso_image_angle(shoulder, hip):
    if shoulder is None or hip is None:
        return None
    dx, dy = shoulder[0] - hip[0], shoulder[1] - hip[1]
    if hypot(dx, dy) <= 1e-9:
        return None
    # Angle to IMAGE horizontal; no floor calibration or spinal analysis.
    return degrees(atan2(abs(dy), abs(dx)))


def validate_pose(data):
    if not isinstance(data, dict):
        raise ValueError("Expected a pose analysis object.")
    width, height, duration, rate = (data.get(k) for k in ("width", "height", "duration", "sample_rate"))
    if not all(finite_number(v) for v in (width, height, duration, rate)):
        raise ValueError("Invalid video metadata.")
    if not (0 < width <= 8192 and 0 < height <= 8192 and 0 < duration <= 60 and 1 <= rate <= 60):
        raise ValueError("Video metadata exceeds supported limits.")
    if data.get("timestamp_source") != "requested_browser_seek_time":
        raise ValueError("Expected browser pose analysis timestamps.")
    frames = data.get("frames")
    if not isinstance(frames, list) or not frames or len(frames) > 3600:
        raise ValueError("Expected 1–3600 ordered pose samples.")
    previous = -1.0
    for i, f in enumerate(frames):
        if not isinstance(f, dict) or f.get("sample_index") != i:
            raise ValueError("Pose samples must have consecutive sample indexes.")
        t = f.get("timestamp_s")
        if not finite_number(t) or not 0 <= t < duration or t <= previous:
            raise ValueError("Invalid or non-increasing sample timestamp.")
        if abs(t - i / rate) > 0.005:
            raise ValueError("Pose sample times do not match the declared sampling rate.")
        if f.get("status") not in {"single_pose", "no_pose", "multiple_poses"}:
            raise ValueError("Invalid pose sample status.")
        if f["status"] == "single_pose" and not isinstance(f.get("landmarks"), dict):
            raise ValueError("Single-pose sample missing landmark object.")
        previous = t
    return width, height, duration, rate, frames


def smooth_at(values, index):
    """Median with a valid center and at least 3 valid neighbors including center.
    Never fill missing centers or present smoothing as observed anatomy.
    """
    if values[index] is None:
        return None
    window = [v for v in values[max(0, index - SMOOTH_RADIUS):index + SMOOTH_RADIUS + 1] if v is not None]
    return median(window) if len(window) >= 3 else None


def rounded(v, digits=2):
    return None if v is None else round(v, digits)


def analyze_movement(data):
    width, height, duration, rate, frames = validate_pose(data)
    coverage = {
        side: sum(all(pixel_point(f, side, j, width, height) is not None for j in CORE_JOINTS) for f in frames)
        for side in ("left", "right")
    }
    # Fixed side for the entire clip. Tie-break is deterministic, not anatomical proof.
    side = max(coverage, key=coverage.get) if max(coverage.values()) else None
    rows = []
    for f in frames:
        shoulder, hip, knee, ankle = (
            pixel_point(f, side, j, width, height) if side else None
            for j in ("shoulder", "hip", "knee", "ankle")
        )
        core_valid = all(p is not None for p in (hip, knee, ankle))
        rows.append({
            "sample_index": f["sample_index"],
            "timestamp_s": f["timestamp_s"],
            "pose_status": f["status"],
            "knee_angle_deg": joint_angle(hip, knee, ankle),
            "hip_angle_proxy_deg": joint_angle(shoulder, hip, knee),
            "torso_to_image_horizontal_deg": torso_image_angle(shoulder, hip),
            "hip_knee_center_delta_px": hip[1] - knee[1] if core_valid else None,
            "hip_ankle_vertical_delta_px": hip[1] - ankle[1] if core_valid else None,
            "observation_type": "derived_from_pose_estimates" if core_valid else "unavailable",
        })
    angles = [r["knee_angle_deg"] for r in rows]
    vertical = [r["hip_ankle_vertical_delta_px"] for r in rows]
    for i, r in enumerate(rows):
        r["knee_angle_smoothed_deg"] = smooth_at(angles, i)
        r["hip_ankle_delta_smoothed_px"] = smooth_at(vertical, i)
        r["angle_jump_flag"] = (
            r["knee_angle_smoothed_deg"] is not None
            and abs(r["knee_angle_deg"] - r["knee_angle_smoothed_deg"]) > OUTLIER_ANGLE_DIFFERENCE
        )

    reps = []
    incomplete = []
    state = "wait_standing"
    stand_run = down_run = missing_run = 0
    last_stand = start = None

    def add_candidate(start_i, end_i):
        segment = rows[start_i:end_i + 1]
        valid = [r for r in segment if r["knee_angle_smoothed_deg"] is not None and r["hip_ankle_delta_smoothed_px"] is not None]
        if not valid:
            return
        min_knee = min(r["knee_angle_smoothed_deg"] for r in valid)
        elapsed = segment[-1]["timestamp_s"] - segment[0]["timestamp_s"]
        if min_knee > MIN_FLEXION_ANGLE or elapsed < MIN_CYCLE_SECONDS:
            incomplete.append({"start_sample": start_i, "end_sample": end_i, "reason": "Insufficient movement for this prototype's cycle detector."})
            return
        # Highest y-relative-to-ankle (image down-positive) is an estimated bottom.
        # It is not the anatomical hip-crease/patella standard.
        bottom = max(valid, key=lambda r: r["hip_ankle_delta_smoothed_px"])
        gaps = [r["sample_index"] for r in segment if r["knee_angle_smoothed_deg"] is None or r["hip_ankle_delta_smoothed_px"] is None]
        jumps = [r["sample_index"] for r in segment if r["angle_jump_flag"]]
        reps.append({
            "rep_id": len(reps) + 1,
            "status": "estimated_candidate",
            "start_sample": start_i,
            "start_timestamp_s": rounded(segment[0]["timestamp_s"], 4),
            "bottom_sample": bottom["sample_index"],
            "bottom_timestamp_s": rounded(bottom["timestamp_s"], 4),
            "end_sample": end_i,
            "end_timestamp_s": rounded(segment[-1]["timestamp_s"], 4),
            "duration_s": rounded(elapsed, 3),
            "bottom_knee_angle_deg": rounded(bottom["knee_angle_deg"]),
            "min_smoothed_knee_angle_deg": rounded(min_knee),
            "bottom_hip_angle_proxy_deg": rounded(bottom["hip_angle_proxy_deg"]),
            "bottom_torso_to_image_horizontal_deg": rounded(bottom["torso_to_image_horizontal_deg"]),
            "bottom_hip_knee_center_delta_px": rounded(bottom["hip_knee_center_delta_px"]),
            "bottom_hip_ankle_delta_smoothed_px": rounded(bottom["hip_ankle_delta_smoothed_px"]),
            "valid_sample_count": len(valid),
            "total_sample_count": len(segment),
            "missing_or_unusable_samples": gaps,
            "angle_jump_samples": jumps,
            "review_required": True,
            "uncertainty": "Candidate cycle and bottom from smoothed 2D pose proxies; visual confirmation required. Gaps are not filled; short gaps may span a candidate. Shoulder occlusion, subject identity, camera tilt, foot movement and true anatomical depth are not verified.",
        })

    for i, r in enumerate(rows):
        angle = r["knee_angle_smoothed_deg"]
        if angle is None or r["hip_ankle_delta_smoothed_px"] is None:
            stand_run = down_run = 0
            missing_run += 1
            if missing_run > MAX_MISSING_SAMPLES:
                if state == "active" and start is not None:
                    incomplete.append({"start_sample": start, "end_sample": i, "reason": "Extended gap in pose evidence."})
                state = "wait_standing"
                last_stand = start = None
            continue
        missing_run = 0
        if angle >= STANDING_ANGLE:
            stand_run += 1
        else:
            stand_run = 0
        if state == "wait_standing":
            if stand_run >= STABLE_SAMPLES:
                state = "ready"
                last_stand = i
        elif state == "ready":
            if stand_run >= STABLE_SAMPLES:
                last_stand = i
            if angle <= DESCENT_ANGLE:
                down_run += 1
            else:
                down_run = 0
            if down_run >= STABLE_SAMPLES and last_stand is not None:
                start = last_stand
                state = "active"
                stand_run = 0
        elif state == "active" and stand_run >= STABLE_SAMPLES:
            end = i - STABLE_SAMPLES + 1
            add_candidate(start, end)
            state = "ready"
            last_stand = i
            start = None
            down_run = 0
    if state == "active" and start is not None:
        incomplete.append({"start_sample": start, "end_sample": len(rows)-1, "reason": "No stable return to standing observed before video ended."})

    return {
        "status": "movement_candidates_generated" if reps else "no_complete_candidate",
        "selected_side": side,
        "side_core_coverage": coverage,
        "total_samples": len(rows),
        "raw_single_pose_samples": sum(f["status"] == "single_pose" for f in frames),
        "missing_or_unusable_core_samples": sum(r["knee_angle_deg"] is None for r in rows),
        "angle_jump_sample_indexes": [r["sample_index"] for r in rows if r["angle_jump_flag"]],
        "rep_candidate_count": len(reps),
        "repetitions": reps,
        "incomplete_candidates": incomplete,
        "sample_rate": rate,
        "timestamp_source": data["timestamp_source"],
        "engineering_settings": {
            "standing_angle_deg": STANDING_ANGLE,
            "descent_angle_deg": DESCENT_ANGLE,
            "minimum_flexion_gate_deg": MIN_FLEXION_ANGLE,
            "stable_samples": STABLE_SAMPLES,
            "maximum_short_gap_samples": MAX_MISSING_SAMPLES,
            "minimum_cycle_seconds": MIN_CYCLE_SECONDS,
            "median_window_samples": 2 * SMOOTH_RADIUS + 1,
            "angle_jump_flag_deg": OUTLIER_ANGLE_DIFFERENCE,
            "note": "Segmentation heuristics only; not reference standards or validated uncertainty thresholds."
        },
        "measurement_limits": [
            "Image coordinates are aspect-corrected, not calibrated 3D or physical distances.",
            "A shoulder–hip line is not spinal curvature or a verified angle to the floor.",
            "Hip-center/knee-center displacement is not hip crease vs patella-top depth.",
            "A pose visibility score is not anatomical accuracy; selected side is only a coverage proxy.",
            "Browser sample timestamps are requested seek times; no exact decoded frame identity.",
            "No barbell tracking or document-based technique verdict is performed here."
        ],
        "samples": rows,
    }
