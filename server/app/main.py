import asyncio
import base64
import os
import secrets

from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.routes.videos import (
    router as video_router,
    cleanup_expired_uploads
)


DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "")
REQUIRE_PASSWORD = os.getenv(
    "REQUIRE_DEMO_PASSWORD", "0"
) == "1"

if REQUIRE_PASSWORD and not DEMO_PASSWORD:
    raise RuntimeError("Set DEMO_PASSWORD before starting.")


async def cleanup_loop():
    while True:
        await asyncio.to_thread(cleanup_expired_uploads)
        await asyncio.sleep(300)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(cleanup_loop())

    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title="SquatLens AI API",
    description="Document-grounded barbell squat analysis",
    version="1.0.0",
    lifespan=lifespan
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["*"]
)


def authorized(header: str) -> bool:

    if not DEMO_PASSWORD:
        return True

    try:
        scheme, encoded = header.split(" ", 1)

        if scheme.lower() != "basic":
            return False

        supplied = base64.b64decode(
            encoded, validate=True
        )

        expected = f"demo:{DEMO_PASSWORD}".encode("utf-8")

        return secrets.compare_digest(supplied, expected)

    except (ValueError, UnicodeError):
        return False


@app.middleware("http")
async def restricted_demo(request: Request, call_next):

    path = request.url.path

    if path != "/health" and not authorized(
        request.headers.get("Authorization", "")
    ):
        return JSONResponse(
            {"detail": "Reviewer access required."},
            status_code=401,
            headers={
                "WWW-Authenticate": 'Basic realm="SquatLens demo"',
                "Cache-Control": "no-store"
            }
        )

    size_header = request.headers.get("content-length")

    if (
        request.method == "POST"
        and path.startswith("/api/videos")
        and size_header
    ):
        try:
            limit = (
                102_000_000
                if path.endswith("/upload")
                else 8_000_000
            )

            size = int(size_header)

            if size < 0 or size > limit:
                return JSONResponse(
                    {"detail": "Request body exceeds the demo limit."},
                    status_code=413
                )

        except ValueError:
            return JSONResponse(
                {"detail": "Invalid Content-Length."},
                status_code=400
            )

    response = await call_next(request)

    if path.startswith("/api/") or path == "/":
        response.headers["Cache-Control"] = "no-store"

    return response


app.include_router(video_router)


@app.get("/health")
def health_check():
    return {"status": "healthy"}


# Serve the React production build.
frontend = (
    Path(__file__).resolve().parents[2]
    / "client"
    / "dist"
)

if (frontend / "index.html").is_file():

    app.mount(
        "/",
        StaticFiles(
            directory=str(frontend),
            html=True
        ),
        name="frontend"
    )

elif REQUIRE_PASSWORD:

    raise RuntimeError("Frontend production build is missing.")

else:

    @app.get("/")
    def root():
        return {
            "message": "Welcome to SquatLens AI API",
            "version": "1.0.0"
        }