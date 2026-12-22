import math
from pathlib import Path

import cv2

from app.config import MAX_VIDEO_DURATION


def get_video_metadata(video_path: Path) -> dict:

    cap = cv2.VideoCapture(str(video_path))

    try:
        if not cap.isOpened():
            raise ValueError("Unable to open video.")

        fps = cap.get(cv2.CAP_PROP_FPS)
        frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)

        if (
            not math.isfinite(fps)
            or not math.isfinite(frame_count)
            or fps <= 0
            or frame_count <= 0
        ):
            raise ValueError("Invalid video metadata.")

        duration = frame_count / fps

        if duration > MAX_VIDEO_DURATION:
            raise ValueError(
                f"Video duration must not exceed "
                f"{MAX_VIDEO_DURATION} seconds."
            )

        success, frame = cap.read()

        if not success or frame is None:
            raise ValueError("Unable to decode video frames.")

        height, width = frame.shape[:2]

        return {
            "fps": round(fps, 2),
            "total_frames": int(frame_count),
            "duration": round(duration, 2),
            "width": width,
            "height": height
        }

    except cv2.error as exc:
        raise ValueError("Unsupported or corrupted video.") from exc

    finally:
        cap.release()
