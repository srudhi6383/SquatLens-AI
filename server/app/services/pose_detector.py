import json
import math
from pathlib import Path

import cv2
import mediapipe as mp

from app.config import (
    MODEL_PATH,
    OUTPUT_DIR,
    MIN_LANDMARK_VISIBILITY,
    MAX_VIDEO_DURATION
)


LANDMARKS = {
    "left_shoulder": 11,
    "right_shoulder": 12,
    "left_hip": 23,
    "right_hip": 24,
    "left_knee": 25,
    "right_knee": 26,
    "left_ankle": 27,
    "right_ankle": 28,
    "left_heel": 29,
    "right_heel": 30,
    "left_foot_index": 31,
    "right_foot_index": 32
}


def extract_landmarks(landmarks, width, height):

    points = {}

    for name, index in LANDMARKS.items():

        lm = landmarks[index]

        x = float(lm.x)
        y = float(lm.y)

        visibility = (
            float(lm.visibility)
            if lm.visibility is not None
            else None
        )

        presence = (
            float(lm.presence)
            if lm.presence is not None
            else None
        )

        if not math.isfinite(x) or not math.isfinite(y):
            points[name] = None
            continue

        usable = (
            visibility is not None
            and visibility >= MIN_LANDMARK_VISIBILITY
            and (presence is None or presence >= 0.5)
            and 0 <= x < 1
            and 0 <= y < 1
        )

        points[name] = {
            "x": round(x, 6),
            "y": round(y, 6),
            "x_px": round(x * width, 2),
            "y_px": round(y * height, 2),
            "visibility": visibility,
            "presence": presence,
            "usable": usable,
            "observation_type": "pose_estimated"
        }

    return points


def draw_pose(frame, points):

    if not points:
        return frame

    for side in ("left", "right"):

        connections = [
            ("shoulder", "hip"),
            ("hip", "knee"),
            ("knee", "ankle"),
            ("ankle", "heel"),
            ("heel", "foot_index")
        ]

        for start, end in connections:

            p1 = points.get(f"{side}_{start}")
            p2 = points.get(f"{side}_{end}")

            if (
                p1 and p2
                and p1["usable"]
                and p2["usable"]
            ):
                cv2.line(
                    frame,
                    (int(p1["x_px"]), int(p1["y_px"])),
                    (int(p2["x_px"]), int(p2["y_px"])),
                    (255, 180, 0),
                    2
                )

    for point in points.values():

        if point and point["usable"]:

            cv2.circle(
                frame,
                (
                    int(point["x_px"]),
                    int(point["y_px"])
                ),
                4,
                (0, 255, 255),
                -1
            )

    return frame


def process_pose(video_path: Path, video_id: str):

    if not MODEL_PATH.is_file():
        raise FileNotFoundError("Pose model not found.")

    options = mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(
            model_asset_path=str(MODEL_PATH)
        ),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_poses=2,
        min_pose_detection_confidence=0.5,
        min_pose_presence_confidence=0.5,
        min_tracking_confidence=0.5
    )

    output_folder = OUTPUT_DIR / video_id
    output_folder.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(video_path))

    frames = []
    previews = []

    frame_index = 0
    single_pose_frames = 0
    multiple_pose_frames = 0
    no_pose_frames = 0

    try:

        if not cap.isOpened():
            raise ValueError("Unable to open video.")

        fps = cap.get(cv2.CAP_PROP_FPS)

        if not math.isfinite(fps) or fps <= 0:
            raise ValueError("Invalid video FPS.")

        reported_count = int(
            cap.get(cv2.CAP_PROP_FRAME_COUNT)
        )

        preview_indexes = {
            0,
            reported_count // 2,
            max(0, reported_count - 1)
        }

        with mp.tasks.vision.PoseLandmarker.create_from_options(
            options
        ) as detector:

            previous_timestamp = -1

            while True:

                success, frame = cap.read()

                if not success:
                    break

                timestamp_s = frame_index / fps

                if timestamp_s >= MAX_VIDEO_DURATION:
                    raise ValueError("Video exceeds duration limit.")

                timestamp_ms = max(
                    round(timestamp_s * 1000),
                    previous_timestamp + 1
                )

                previous_timestamp = timestamp_ms

                height, width = frame.shape[:2]

                rgb_frame = cv2.cvtColor(
                    frame,
                    cv2.COLOR_BGR2RGB
                )

                mp_image = mp.Image(
                    image_format=mp.ImageFormat.SRGB,
                    data=rgb_frame
                )

                result = detector.detect_for_video(
                    mp_image,
                    timestamp_ms
                )

                pose_count = len(result.pose_landmarks)

                points = None

                if pose_count == 1:

                    points = extract_landmarks(
                        result.pose_landmarks[0],
                        width,
                        height
                    )

                    status = "single_pose"
                    single_pose_frames += 1

                elif pose_count > 1:

                    status = "multiple_poses"
                    multiple_pose_frames += 1

                else:

                    status = "no_pose"
                    no_pose_frames += 1

                frames.append({
                    "frame_index": frame_index,
                    "timestamp_s": round(timestamp_s, 4),
                    "status": status,
                    "landmarks": points
                })

                if frame_index in preview_indexes:

                    preview = draw_pose(
                        frame.copy(),
                        points
                    )

                    cv2.putText(
                        preview,
                        "Estimated pose",
                        (8, 20),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.45,
                        (0, 255, 255),
                        1
                    )

                    preview_name = (
                        f"preview_{frame_index}.jpg"
                    )

                    if cv2.imwrite(
                        str(output_folder / preview_name),
                        preview
                    ):
                        previews.append(preview_name)

                frame_index += 1

    finally:

        cap.release()

    if not frames:
        raise ValueError("No video frames processed.")

    coverage = round(
        single_pose_frames / frame_index * 100,
        2
    )

    summary = {
        "video_id": video_id,
        "model": "MediaPipe Pose Landmarker Lite",
        "total_frames_processed": frame_index,
        "reported_frame_count": reported_count,
        "single_pose_frames": single_pose_frames,
        "multiple_pose_frames": multiple_pose_frames,
        "no_pose_frames": no_pose_frames,
        "single_pose_coverage_percent": coverage,
        "timestamp_source": "estimated_from_fps",
        "previews": previews
    }

    output_file = output_folder / "pose.json"

    with output_file.open("w", encoding="utf-8") as f:

        json.dump({
            "summary": summary,
            "frames": frames
        }, f, indent=2)

    return summary
