# SquatLens AI

A side-view barbell squat review application built for the Novulis Product & Engineering hiring assignment. Upload a clip, inspect the annotated movement, select a repetition and review evidence-linked findings against the supplied squat reference.

**Evidence over confidence:** the application separates model-estimated landmarks, image-tracking candidates and human-confirmed observations. A missing or uncertain finding is **Cannot assess**, never an invented pass, fail, or injury-risk score.

## Live reviewer demo

**Live URL:** [REPLACE AFTER DEPLOYMENT]. The hosted service is intended as a password-protected reviewer demo, not an unrestricted public upload service. Username: `demo`; send the password privately with the application, never in the repo. See [DEPLOYMENT.md](DEPLOYMENT.md).

## Run locally

Tested on Windows with Python 3.12 and a recent Node.js version. Use Node 22.12+ (or the version required by the locked Vite dependency). Chrome or another Chromium-based browser is recommended for local video decoding and WebAssembly.

### 1. Backend (from the repository root, PowerShell)

```powershell
cd server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

FastAPI docs: http://127.0.0.1:8000/docs

If shell activation is unavailable, run the installed interpreter directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend (another terminal, from the repository root)

```powershell
cd client
npm ci
node scripts/setup-model.mjs
npm run dev
```

Open http://localhost:5173. The setup script copies the matching WebAssembly files from the installed MediaPipe package and downloads the pinned Lite model if absent. If automatic model download fails, download the model from [Google's MediaPipe model storage](https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task) into `client/public/models/pose_landmarker_lite.task`, then rerun the script.

No API keys, cloud AI account or database is required. Optional frontend environment variable: `VITE_API_URL` (backend base URL, defaults to `http://127.0.0.1:8000`). The backend must allow the frontend origin if using separate hosts. Do not commit secret values.

The hosted single-service Docker build serves React and FastAPI at the same origin. A Basic Auth password is required for the hosted reviewer demo; local development has no password by default. The demo has limited upload capacity, one concurrent video-processing operation, and best-effort expiry after one hour of inactivity. It is not production-grade authentication, privacy or rate limiting. Local launch remains the reproducible fallback.

## User workflow

1. Choose a side-view MP4 or WebM (up to 60 seconds and 100 MB). Use a steady camera with the lifter, feet, bar end and floor visible.
2. Mark the visible center of the plate hub in the first decoded frame or explicitly skip bar tracking.
3. Analyze the clip. MediaPipe runs on the browser; the backend performs movement analysis, bar tracking and rule evaluation.
4. Play the result with synchronized overlays. Amber denotes pose estimates; teal denotes image-match candidates; white denotes the manual bar seed.
5. Select a rep; click its timestamp to navigate to its estimated bottom or to individual evidence. Expand the source and limitation details.
6. Optional: if you can genuinely verify the anatomy or observation, use Review evidence to confirm depth landmarks, visible foot contact or the bar path. Skip if unclear.
7. Download the JSON report. After editing the skill, the Reassess rules button reloads it and evaluates the same inputs.

## Architecture

```mermaid
flowchart TD
    U[New user video] --> F[React/Vite UI]
    F --> P[MediaPipe Lite via browser WASM]
    F --> A[FastAPI upload and decoded frame endpoints]
    P --> M[2D movement estimates and rep candidates]
    A --> B[OpenCV adaptive bar-hub tracking]
    M --> E[Evidence-aware deterministic assessment]
    B --> E
    S[skills/squat_rules.json] --> E
    H[Optional human review] --> E
    E --> R[Overlays, per-rep findings, citations and JSON]
```

| Module | Responsibility |
| --- | --- |
| `client/src/services/poseService.ts` | Video decoding/seek sampling and MediaPipe pose estimates |
| `client/src/pages/SquatLens.tsx` | Consumer workflow, overlays, findings and review controls |
| `server/app/services/movement_service.py` | Aspect-corrected image geometry, robust smoothing and rep candidates |
| `server/app/services/bar_tracking_service.py` | Manual seed, fixed anchor plus adaptive template, backward check and gap handling |
| `server/app/services/assessment_service.py` | Loads rule skill, evaluates evidence gates, returns findings and provenance |
| `server/app/services/review_frame_service.py` | Extracts exact sequentially decoded review frames |
| `skills/squat_rules.json` | 18 reusable, cited reference criteria and evaluation policy |

The supplied reference is a particular low-bar squat method; no universal safety claims are made. Reference pages 1–35 are combined PDF pages 4–38. Every rule carries both page schemes and source sections.

## Verification

From `server/`, with its virtual environment active:

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

From `client/`:

```powershell
npm run build
```

The actual common sample was analyzed end-to-end: 2 repetition candidates, 34 source-linked findings and 235/235 post-seed bar image-match candidates. All 34 automated verdicts were Cannot assess because no anatomical/qualitative human verification was supplied. The report contains descriptive measurements and actionable evidence requirements. The bar coverage is not anatomical or tracking accuracy.

A deliberately unsuitable test derived from the common sample crops away the lifter and bar. It produced zero complete repetition candidates and two set-level Cannot assess findings. This is a failure-case test, not an independently sourced recording.

See `evidence/VERIFICATION.md`, evidence JSON files and screenshots. The reference sample is [the assignment's common YouTube video](https://youtube.com/shorts/TRvg083BrXY). The screenshots and reports are evidence only; the application processes newly uploaded media instead of loading stored results.

## Scope and limitations

- Video geometry is 2D and uncalibrated; pixels are not physical distances.
- Pose landmarks are estimates and may be wrong or occluded despite high visibility values. Rep boundaries and bottom positions are candidates.
- Barbell tracking requires a visible manual seed; appearance changes, occlusion, camera motion and drift remain difficult. Gaps are not filled.
- Automatic measurements are descriptive; depth classification requires manually confirmed anatomical landmarks and plausible bounds. Other qualitative rules abstain unless a supported human review satisfies evidence requirements.
- This is not a model that determines medical safety, injury risk, strength or readiness. No generic model-generated exercise advice or unsupported document thresholds.
- The reviewer-only demo uses shared Basic Auth, bounded temporary uploads and best-effort expiry, not per-user authorization, a production retention guarantee or an asynchronous worker fleet. Do not upload sensitive footage. Hosted instances can restart and lose stored clips.

See [BUILD_NOTES.md](BUILD_NOTES.md), [AI_USAGE.md](AI_USAGE.md), and [DEMO_GUIDE.md](DEMO_GUIDE.md).
