from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]

UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".mp4", ".webm"}

MAX_FILE_SIZE = 100_000_000  # 100 MB
MAX_VIDEO_DURATION = 60      # seconds
MODEL_PATH = BASE_DIR / "models" / "pose_landmarker_lite.task"

OUTPUT_DIR = BASE_DIR / "outputs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MIN_LANDMARK_VISIBILITY = 0.5