# SquatLens UI verification

These artifacts are from a live browser test using newly uploaded media, not a precomputed results screen. A temporary Vite/React test project used the supplied pose-service implementation, MediaPipe Tasks Vision 1.5.0 and the Lite pose model, Chromium 158, plus the actual movement, adaptive bar tracker and document-assessment services behind temporary FastAPI routes matching the app contract. The local Windows repository itself was not available to this test environment. Repeat the flow in the submitted repo.

## Common assignment sample
- Input: Back Squat (side view) - fileshot.mp4 (the provided copy of the assignment common sample).
- Two candidate reps; bottom times 2.13 s and 6.13 s in this run.
- 114 of 119 sampled frames reported one pose; this can vary with browser/model/runtime. A pose report is not proof of anatomical accuracy.
- 235/235 post-seed barbell frames have image-match candidates (100% coverage, not 100% accuracy). The first frame is manually marked.
- 34 document-cited findings, all cannot assess without verified manual evidence. Descriptive joint and bar measurements are included; unknown is not failure.
- The screenshot shows actual overlays paused at the first candidate bottom. The estimated shoulder can be occluded by the plate; the amber skeleton is not ground truth. See earlier 15-frame bar-hub contact sheet for manual visual placement inspection.

## Deliberately unsuitable clip
- The file unsuitable_ceiling_crop.mp4 is a derived test input, not an independent original video: it crops the original to its upper 270 × 120 pixels, removing the lifter and bar.
- This tests failure under extreme framing. Unexpectedly MediaPipe reported one pose in 119/119 samples, even though no lifter is visible. The movement stage found zero complete rep candidates, no rep-level findings, no passing/failing verdicts, and two set-level cannot-assess findings.
- UI was corrected to hide overlays by default when there are no complete rep candidates and to explicitly explain possible false-positive pose detections. Users may enable estimates for debugging; this is not a validated person-presence gate. The screenshot is from a rerun after the correction.

## Other live UI checks
- The TypeScript strict check and Vite production build passed.
- Exact review-frame extraction tested for decoded frames 0, 64, 184, 235, plus invalid -1 and 236: decoded PNG pixels match sequentially decoded source frames; invalid indices rejected.
- Review marks/reset, disabled save without confirmations, review submission and removal were tested. A simulated foot-contact reviewer selection was used ONLY to verify wiring and immediately removed. It is not a genuine human review of the video's technique; neither saved report includes it.
- Mobile viewport 390 px had no horizontal document overflow.
- Automatic depth and other quantitative judgments are intentionally not claimed without sufficient evidence. Manual verification is optional and reported separately. User should repeat the demo on their own local app.
