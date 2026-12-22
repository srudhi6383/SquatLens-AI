"""Extract an exact sequentially decoded frame for manual evidence review."""
from pathlib import Path
import cv2


def extract_review_frame(video_path: Path, frame_index: int) -> bytes:
    if frame_index < 0:
        raise ValueError("Frame index must be non-negative.")
    cap = cv2.VideoCapture(str(video_path))
    try:
        if not cap.isOpened():
            raise ValueError("Unable to open video.")
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if total > 0 and frame_index >= total:
            raise ValueError("Frame index is outside the video.")
        # Sequential decode: avoid ambiguous keyframe seeking. Uploaded clips are <=60 s.
        for _ in range(frame_index + 1):
            ok, frame = cap.read()
            if not ok:
                raise ValueError("Requested frame could not be decoded.")
        ok, encoded = cv2.imencode(".png", frame)
        if not ok:
            raise ValueError("Unable to encode review frame.")
        return encoded.tobytes()
    finally:
        cap.release()
