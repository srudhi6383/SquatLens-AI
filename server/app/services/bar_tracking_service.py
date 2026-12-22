"""Manual seed + anchored adaptive image matching for a visible barbell end (not a pose proxy).
All tracking thresholds are engineering heuristics, not squat standards.
"""
from pathlib import Path
import math
import cv2
import numpy as np

MAX_EDGE = 640
MIN_MATCH = 0.70
MIN_PEAK_MARGIN = 0.06
MAX_MISSING = 5


def seed_frame(video_path: Path) -> bytes:
    cap = cv2.VideoCapture(str(video_path))
    try:
        ok, frame = cap.read()
        if not ok:
            raise ValueError("Unable to decode first video frame.")
        ok, encoded = cv2.imencode(".png", frame)
        if not ok:
            raise ValueError("Unable to encode first video frame.")
        return encoded.tobytes()
    finally:
        cap.release()


class HubTracker:
    """Fixed anchor + recent high-quality patch with a backward-match check."""
    def __init__(self, gray, x, y, radius_fraction=0.055):
        h, w = gray.shape
        if not (math.isfinite(x) and math.isfinite(y) and 0 <= x <= 1 and 0 <= y <= 1):
            raise ValueError("Seed must be normalized to [0, 1].")
        if not 0.025 <= radius_fraction <= 0.15:
            raise ValueError("Template radius fraction must be 0.025–0.15.")
        self.cx, self.cy = round(x * (w - 1)), round(y * (h - 1))
        self.r = max(5, round(radius_fraction * min(w, h)))
        r = self.r
        if not (r <= self.cx < w - r and r <= self.cy < h - r):
            raise ValueError("Seed is too close to the image edge.")
        self.template = self._patch(gray, (self.cx, self.cy))
        if float(self.template.std()) < 8:
            raise ValueError("Seed patch lacks texture. Select the visible center/hub.")
        self.recent = self.template.copy()
        self.previous = gray.copy()
        self.search = max(2 * r, round(0.065 * max(w, h)))
        self.missing = 0
        self.stopped = False

    def _patch(self, gray, point):
        x, y = point
        r = self.r
        return gray[y-r:y+r+1, x-r:x+r+1].copy()

    def _match(self, template, gray, center, distance):
        h, w = gray.shape
        cx, cy = center
        r = self.r
        x0, y0 = max(0, cx-distance-r), max(0, cy-distance-r)
        x1, y1 = min(w, cx+distance+r+1), min(h, cy+distance+r+1)
        roi = gray[y0:y1, x0:x1]
        if roi.shape[0] < template.shape[0] or roi.shape[1] < template.shape[1]:
            return None, -1.0, -1.0
        scores = cv2.matchTemplate(roi, template, cv2.TM_CCOEFF_NORMED)
        scores = np.nan_to_num(scores, nan=-1.0, posinf=-1.0, neginf=-1.0)
        _, score, _, (px, py) = cv2.minMaxLoc(scores)
        rivals = scores.copy()
        exclusion = max(3, r // 2)
        rivals[max(0, py-exclusion):py+exclusion+1,
               max(0, px-exclusion):px+exclusion+1] = -1
        margin = float(score) - float(rivals.max())
        return (x0+px+r, y0+py+r), float(score), margin

    def _reject(self, score, reason):
        self.missing += 1
        self.stopped = self.missing >= MAX_MISSING
        return None, score, reason

    def update(self, gray):
        if self.stopped:
            return None, None, "tracking_lost"
        last = (self.cx, self.cy)
        d = self.search * min(2, self.missing + 1)
        anchor, a_score, a_margin = self._match(self.template, gray, last, d)
        recent, r_score, r_margin = self._match(self.recent, gray, last, d)
        anchor_ok = anchor is not None and a_score >= MIN_MATCH and a_margin >= MIN_PEAK_MARGIN
        recent_ok = recent is not None and r_score >= 0.80 and r_margin >= MIN_PEAK_MARGIN

        # Never switch silently between two competing reliable-looking positions.
        if anchor_ok and recent_ok and math.dist(anchor, recent) > max(3, self.r/3):
            return self._reject(max(a_score, r_score), "conflicting_matches")
        if anchor_ok:
            point, score, status = anchor, a_score, "template_match"
        elif recent_ok:
            point, score, status = recent, r_score, "adaptive_match"
        else:
            reason = "weak_match" if a_score < MIN_MATCH and r_score < 0.80 else "ambiguous_match"
            return self._reject(max(a_score, r_score), reason)

        patch = self._patch(gray, point)
        if float(patch.std()) < 8:
            return self._reject(score, "low_texture")
        # Check that the candidate patch finds the previous accepted location.
        reverse, reverse_score, reverse_margin = self._match(patch, self.previous, last, d)
        if (reverse is None or reverse_score < 0.65 or
            reverse_margin < 0.04 or math.dist(reverse, last) > max(2, self.r/4)):
            return self._reject(score, "backward_check_failed")

        self.cx, self.cy = point
        self.missing = 0
        self.previous = gray.copy()
        # Adapt only high-confidence, backward-consistent observations.
        # The first-frame anchor stays immutable.
        if (anchor_ok and a_score >= 0.80) or (recent_ok and r_score >= 0.86):
            self.recent = patch
        return point, score, status


def track_bar_path(video_path: Path, x: float, y: float, radius_fraction: float = 0.055):
    cap = cv2.VideoCapture(str(video_path))
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError("Video FPS is unavailable.")
        ok, frame = cap.read()
        if not ok:
            raise ValueError("Unable to decode first video frame.")
        original_h, original_w = frame.shape[:2]
        scale = min(1.0, MAX_EDGE / max(original_w, original_h))
        w, h = max(1, round(original_w * scale)), max(1, round(original_h * scale))
        if min(w, h) < 20:
            raise ValueError("Video resolution is too small for tracking.")

        def gray(image):
            if image.shape[:2] != (original_h, original_w):
                raise ValueError("Video changes resolution during decoding.")
            if scale < 1:
                image = cv2.resize(image, (w, h), interpolation=cv2.INTER_AREA)
            return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

        tracker = HubTracker(gray(frame), x, y, radius_fraction)
        points = []
        i = 0
        while ok:
            if i == 0:
                point, score, status = (tracker.cx, tracker.cy), None, "manual_seed"
            else:
                point, score, status = tracker.update(gray(frame))
            points.append({
                "frame_index": i,
                "timestamp_s": round(i / fps, 4),
                "x": round(point[0] / (w - 1), 6) if point is not None else None,
                "y": round(point[1] / (h - 1), 6) if point is not None else None,
                "match_score": round(score, 4) if score is not None else None,
                "status": status,
                "observation_type": (
                    "manual_image_mark" if status == "manual_seed" else
                    "image_match_candidate" if point is not None else "unavailable"
                ),
            })
            i += 1
            ok, frame = cap.read()
        tracked = [p for p in points if p["status"] in ("template_match", "adaptive_match")]
        xs = [p["x"] for p in tracked]
        return {
            "method": "manual_seed_anchored_adaptive_template",
            "timestamp_source": "frame_index_divided_by_reported_fps",
            "fps": fps, "width": original_w, "height": original_h,
            "total_frames": len(points),
            "manual_seed_frames": 1,
            "tracked_frames": len(tracked),
            "anchor_match_frames": sum(p["status"] == "template_match" for p in tracked),
            "adaptive_match_frames": sum(p["status"] == "adaptive_match" for p in tracked),
            "unavailable_frames": len(points) - len(tracked) - 1,
            "tracking_coverage": round(len(tracked) / max(1, len(points)-1), 4),
            "horizontal_span_px": round((max(xs)-min(xs)) * (original_w-1), 2) if len(xs)>1 else None,
            "review_required": True,
            "uncertainty": (
                "A user marks the visible bar end on frame 0; later points are image-match "
                "candidates, not independently verified bar centers. Recent patches adapt only after a backward check; drift remains possible. Scores are not probabilities. "
                "No interpolation. Tracking stops after five consecutive rejected matches. "
                "Camera shake, rotation, scale change and look-alike objects may cause error. "
                "Horizontal span of tracked points only is not a squat-rule verdict."
            ),
            "points": points,
        }
    finally:
        cap.release()
