from pathlib import Path
from uuid import UUID, uuid4
from threading import Lock
import time

from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.config import UPLOAD_DIR, ALLOWED_EXTENSIONS, MAX_FILE_SIZE
from app.services.video_service import get_video_metadata
from app.services.movement_service import analyze_movement
from app.services.bar_tracking_service import seed_frame, track_bar_path
from app.services.assessment_service import assess_video
from app.services.review_frame_service import extract_review_frame

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
router = APIRouter(prefix="/api/videos", tags=["Videos"])
UPLOAD_TTL_SECONDS = 60 * 60
MAX_STORED_VIDEOS = 12
MAX_STORED_BYTES = 400_000_000
storage_lock = Lock()
video_work_lock = Lock()


def managed_uploads():
    for path in UPLOAD_DIR.iterdir():
        if not path.is_file() or path.suffix.lower() not in ALLOWED_EXTENSIONS:
            continue
        try:
            if UUID(hex=path.stem).hex == path.stem:
                yield path
        except ValueError:
            continue


def _cleanup_unlocked():
    cutoff = time.time() - UPLOAD_TTL_SECONDS
    for path in managed_uploads():
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
        except OSError:
            # A temporary file lock should not crash the service.
            continue


def cleanup_expired_uploads():
    # Never expire files while a decoder is working or an upload is being written.
    if not video_work_lock.acquire(blocking=False):
        return
    try:
        with storage_lock:
            _cleanup_unlocked()
    finally:
        video_work_lock.release()


@router.post("/upload", status_code=201)
def upload_video(file: UploadFile = File(...)):
    extension = Path(file.filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(415, "Only MP4 and WebM videos are supported.")
    if not video_work_lock.acquire(blocking=False):
        raise HTTPException(429, "Demo is processing another request. Please retry shortly.")
    try:
        with storage_lock:
            _cleanup_unlocked()
            existing = list(managed_uploads())
            stored = sum(p.stat().st_size for p in existing)
            if len(existing) >= MAX_STORED_VIDEOS or stored >= MAX_STORED_BYTES:
                raise HTTPException(429, "Demo upload capacity reached. Retry after expiry.")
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
                            raise HTTPException(413, "File size must not exceed 100 MB.")
                        if stored + file_size > MAX_STORED_BYTES:
                            raise HTTPException(429, "Demo upload capacity reached.")
                        buffer.write(chunk)
                if file_size == 0:
                    raise HTTPException(400, "The uploaded video is empty.")
                metadata = get_video_metadata(video_path)
                completed = True
                return {
                    "success": True, "message": "Video uploaded successfully",
                    "video_id": video_id, "filename": filename, "file_size": file_size,
                    "status": "uploaded", "metadata": metadata
                }
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            finally:
                if not completed:
                    video_path.unlink(missing_ok=True)
    finally:
        video_work_lock.release()


def find_uploaded_video(video_id: UUID):
    with storage_lock:
        _cleanup_unlocked()
        for ext in ALLOWED_EXTENSIONS:
            path = UPLOAD_DIR / f"{video_id.hex}{ext}"
            if path.is_file():
                path.touch()  # Renew expiry on active use.
                return path
    raise HTTPException(404, "Video not found or expired; upload it again.")


@router.post("/movement")
def calculate_movement(payload: dict):
    try:
        return analyze_movement(payload)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class BarSeed(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


def begin_video_work():
    if not video_work_lock.acquire(blocking=False):
        raise HTTPException(429, "Demo is processing another request. Please retry shortly.")


@router.get("/{video_id}/bar-seed-frame")
def get_bar_seed_frame(video_id: UUID):
    begin_video_work()
    try:
        return Response(seed_frame(find_uploaded_video(video_id)), media_type="image/png")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        video_work_lock.release()


@router.post("/{video_id}/bar-path")
def analyze_bar_path(video_id: UUID, payload: BarSeed):
    begin_video_work()
    try:
        return track_bar_path(find_uploaded_video(video_id), payload.x, payload.y)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        video_work_lock.release()


@router.post("/{video_id}/assessment")
def assess_squat_video(video_id: UUID, payload: dict):
    begin_video_work()
    try:
        return assess_video(find_uploaded_video(video_id), payload)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(500, str(exc)) from exc
    finally:
        video_work_lock.release()


@router.get("/{video_id}/review-frame/{frame_index}")
def get_review_frame(video_id: UUID, frame_index: int):
    begin_video_work()
    try:
        return Response(
            extract_review_frame(find_uploaded_video(video_id), frame_index),
            media_type="image/png"
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        video_work_lock.release()
