# Apply this release patch to the existing SquatLens-AI repository

This archive is **not** the whole project. It contains deployment wiring and submission documentation. Keep the working frontend, pose service, inference assets, existing backend services, skill, and tests.

1. Back up or commit the working project first. Stop the running development servers.
2. Extract this ZIP into the existing repository root (the directory containing `client/`, `server/` and `skills/`). Review and accept replacements for `server/app/main.py`, `server/app/routes/videos.py`, `server/requirements.txt` and the documentation/build files if they already exist.
3. Append the contents of `gitignore_additions.txt` to your existing root `.gitignore`; do not replace other rules. Do not commit the ZIP itself. Verify the root `.dockerignore` was extracted.
4. IMPORTANT: This release removes the unused native Python MediaPipe endpoint `POST /api/videos/{video_id}/pose` and native Python MediaPipe dependency. The shipped browser-based pose flow does not need either. Keep the original pose_detector.py in source history if useful, but tests and code must not depend on importing it in the release environment.
5. For the existing UI headings, optionally append this to `client/src/pages/SquatLens.css` if headings are pale or unreadable:
   ```css
   .sl h2, .sl h3 { color: #17312a; }
   ```
   In Chrome, press Ctrl+0 to restore normal browser zoom.
6. Keep the evidence archive contents in an `evidence/` directory. Commit only artifacts you are authorized to share; do not post the original PDF or unrelated personal footage.
7. Follow DEPLOYMENT.md's clean local test first. The new runtime list was installed and regression-tested in a Linux harness, but the final project and full Docker image have not been tested on your machine or deployed. A fresh venv avoids conflicting native OpenCV/MediaPipe installs.
8. Fill in actual active time and actual hosted plan/cost in BUILD_NOTES.md, replace the README live URL placeholder only once the hosted URL works, and read all notes to ensure they match what you actually did. If you kept old experimental tests, review any failures against the final tracker before submission.

Do not share passwords in source, Git, or chat. Any hosted service has to be intentionally enabled and verified.
