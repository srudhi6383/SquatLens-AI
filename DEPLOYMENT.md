# Deploy the reviewer demo (Render, one Docker web service)

The Dockerfile installs the browser assets from the locked npm dependency, downloads the pinned MediaPipe model, builds the frontend with a relative API URL, and serves that build with FastAPI. It uses only the headless Python OpenCV runtime. The legacy server-side MediaPipe route was removed because the shipped app performs pose inference in the browser.

## Before publishing

- Back up your existing tracked files or commit your current working code.
- Apply the release files at their matching paths, including the dot-prefixed `.dockerignore`.
- Keep the existing `server/app/config.py`, `video_service.py`, the movement/bar/assessment/review services, `skills/squat_rules.json`, existing working browser pose service, frontend and tests.
- Ensure `client/package-lock.json` is committed. Do not commit uploaded videos, raw reference PDF, private material, secrets, `.venv`, `.venv-release`, `node_modules`, or generated model/WASM binaries. Share any assignment media/evidence only with the permitted audience. The shared demo password must never be committed.
- Complete the actual-time field in BUILD_NOTES.md.
- Run the clean-environment test and build below before pushing.

### Local clean test (from repository root)

```powershell
cd server
python -m venv .venv-release
.\.venv-release\Scripts\python.exe -m pip install -r requirements.txt
.\.venv-release\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
.\.venv-release\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a separate terminal:

```powershell
cd client
npm ci
node scripts/setup-model.mjs
npm run build
npm run dev
```

Test a new upload and export a report. Confirm that the new review endpoint, reassessment and report export work. The local development server does not require a password unless you explicitly set `DEMO_PASSWORD`.

### Optional Docker check when Docker Desktop is installed

From repo root:

```powershell
docker build -t squatlens-ai .
docker run --rm -p 8000:10000 -e DEMO_PASSWORD squatlens-ai
```

Set `DEMO_PASSWORD` in the current environment first using your own private secret. The `-e DEMO_PASSWORD` flag passes the environment variable without putting the secret in command-line arguments. Open http://localhost:8000. Username is `demo`.

## Render dashboard

1. Push the complete repository to GitHub, with the `Dockerfile` in the root.
2. Sign into [Render](https://dashboard.render.com/). Create a **Web Service**, and connect the GitHub repository and branch.
3. Set Language/Runtime to **Docker**. Root Directory: leave blank (the repo root). Dockerfile path: `./Dockerfile`. Docker build context: repo root. Leave Docker command unset (use the Dockerfile's command).
4. Choose the Free compute plan if available and its constraints are acceptable, or choose a paid plan only if you intentionally want that cost. The free plan is suitable for a limited demonstration, not a production SLA.
5. Under environment variables add `DEMO_PASSWORD`, with a strong, unique secret of your choice. The image sets `REQUIRE_DEMO_PASSWORD=1` to fail deployment if a password is missing. Do not paste the secret into README, logs, source or chat. Optional `PORT` is provided by Render; the app binds to `0.0.0.0` on that port.
6. Set Health Check Path to `/health`.
7. Deploy and inspect actual build logs. After deploy succeeds, open the generated HTTPS URL. Enter username `demo` and your password at the browser authentication prompt.
8. Run the supplied common sample and an unsuitable test as newly uploaded videos through the hosted app. Test on another browser or private window; export reports. Verify `/health`, the frontend, WASM/model loading, bar tracking, review frame requests and report download. Only after this works should you add the actual URL to README and submit.

If using a private repository, explicitly give Novulis access to the source or a permitted archive. Share reviewer credentials privately in the application or a separate email.

## Runtime limits and fallback

- On Render's Free web service, the instance may go idle and take time to wake; filesystem writes are ephemeral and may disappear on restarts or redeploys. The hosted app is CPU/memory constrained. Use short, modest-resolution videos.
- Uploads are bounded to 100 MB each, at most 12 managed temporary clips and 400 MB total; video work is serialized. Application cleanup runs every five minutes and attempts to expire managed uploads after one hour of inactivity. These are prototype safeguards, not strict retention or public-service abuse guarantees.
- Do not upload sensitive or personal footage. This demo uses shared Basic Auth, not user-specific access control. Use HTTPS outside local development. Never share the password publicly.
- If the hosted build or inference is unreliable, retain the fully reproducible local launch. The assignment expressly permits local execution with an explanation. Do not submit an untested URL or claim public availability before deployment.

Official provider docs: [Docker deploys](https://render.com/docs/docker), [Web services and ports](https://render.com/docs/web-services), [Free service limitations](https://render.com/docs/free).
