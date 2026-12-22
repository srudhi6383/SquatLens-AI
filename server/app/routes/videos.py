from pathlib import Path
from uuid import uuid4
from uuid import UUID
from app.services.pose_detector import process_pose
from fastapi import APIRouter, UploadFile, File, HTTPException
from app.services.movement_service import analyze_movement
from app.config import (
    UPLOAD_DIR,
    ALLOWED_EXTENSIONS,
    MAX_FILE_SIZE
)
from app.services.video_service import get_video_metadata
from fastapi.responses import Response
from pydantic import BaseModel, Field
from app.services.bar_tracking_service import (
    seed_frame,
    track_bar_path,
)
from app.services.assessment_service import assess_video
from app.services.review_frame_service import extract_review_frame

router = APIRouter(
    prefix="/api/videos",
    tags=["Videos"]
)


@router.post("/upload", status_code=201)
def upload_video(file: UploadFile = File(...)):

    extension = Path(file.filename or "").suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Only MP4 and WebM videos are supported."
        )

    video_id = uuid4().hex
    filename = f"{video_id}{extension}"
    video_path = UPLOAD_DIR / filename

    file_size = 0
    completed = False

    try:
        with video_path.open("wb") as buffer:

            while True:
                chunk = file.file.read(1024 * 1024)

                if not chunk:
                    break

                file_size += len(chunk)

                if file_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="File size must not exceed 100 MB."
                    )

                buffer.write(chunk)

        if file_size == 0:
            raise HTTPException(
                status_code=400,
                detail="The uploaded video is empty."
            )

        metadata = get_video_metadata(video_path)

        completed = True

        return {
            "success": True,
            "message": "Video uploaded successfully",
            "video_id": video_id,
            "filename": filename,
            "file_size": file_size,
            "status": "uploaded",
            "metadata": metadata
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc)
        ) from exc

    finally:
        if not completed:
            video_path.unlink(missing_ok=True)


@router.post("/{video_id}/pose")
def analyze_video_pose(video_id: UUID):

    safe_id = video_id.hex

    video_path = next(
        (
            UPLOAD_DIR / f"{safe_id}{ext}"
            for ext in ALLOWED_EXTENSIONS
            if (UPLOAD_DIR / f"{safe_id}{ext}").is_file()
        ),
        None
    )

    if video_path is None:
        raise HTTPException(
            status_code=404,
            detail="Video not found."
        )

    try:

        result = process_pose(video_path, safe_id)

        return {
            "success": True,
            "status": "pose_processing_completed",
            "data": result
        }

    except FileNotFoundError as exc:

        raise HTTPException(
            status_code=503,
            detail=str(exc)
        ) from exc

    except ValueError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc)
        ) from exc

@router.post("/movement")
def calculate_movement(payload: dict):

    try:
        return analyze_movement(payload)

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc)
        ) from exc

class BarSeed(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


def find_uploaded_video(video_id: UUID):
    for ext in ALLOWED_EXTENSIONS:
        path = UPLOAD_DIR / f"{video_id.hex}{ext}"

        if path.is_file():
            return path

    raise HTTPException(
        status_code=404,
        detail="Video not found"
    )


@router.get("/{video_id}/bar-seed-frame")
def get_bar_seed_frame(video_id: UUID):
    video_path = find_uploaded_video(video_id)

    try:
        return Response(
            content=seed_frame(video_path),
            media_type="image/png"
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc)
        )


@router.post("/{video_id}/bar-path")
def analyze_bar_path(video_id: UUID, payload: BarSeed):
    video_path = find_uploaded_video(video_id)

    try:
        return track_bar_path(
            video_path,
            payload.x,
            payload.y
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc)
        )

@router.post("/{video_id}/assessment")
def assess_squat_video(video_id: UUID, payload: dict):
    video_path = find_uploaded_video(video_id)

    try:
        return assess_video(video_path, payload)

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc)
        )

    except RuntimeError as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc)
        )

@router.get("/{video_id}/review-frame/{frame_index}")
def get_review_frame(video_id: UUID, frame_index: int):
    video_path = find_uploaded_video(video_id)

    try:
        return Response(
            content=extract_review_frame(
                video_path,
                frame_index
            ),
            media_type="image/png"
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc)
        )

