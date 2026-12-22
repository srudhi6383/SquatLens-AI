# Build notes — SquatLens AI

## Product objective

A lifter or coach can review a set without manually scrubbing every frame or relying on generic form advice. The application finds candidate cycles, makes image evidence navigable and applies the supplied reference. The first release focuses on useful review rather than claiming automated biomechanical diagnosis.

## Time and cost

- **Actual active build time:** Approximately 4-5 hours (retrospective estimate), including planning, development, debugging, testing, documentation and deployment.
- **Build cost:** No separately metered inference API, database or paid hosting was used for the local prototype. Existing development hardware, Internet and any existing ChatGPT subscription are not zero-cost resources; they are excluded from incremental cloud/API spend.
- **Per-video cost (local):** approximately $0 in external API charges; processing uses browser CPU, backend CPU, local storage and electricity. Actual latency depends on duration, resolution, browser and hardware. No specific processing-time or hosted-cost benchmark is claimed.
- **Hosted reviewer demo:** Deployed on Render using a Free Docker Web Service. No metered AI inference API or paid database is required. Incremental hosting cost is $0, subject to free-tier usage limits. The service may experience cold starts and temporary uploaded files may be lost on restart.

## Key engineering decisions

| Decision | Rationale and trade-off |
| --- | --- |
| React + TypeScript and Vite | A responsive single-page app and predictable browser model integration; browsers must support chosen media formats and WASM. |
| MediaPipe Lite in browser (15 samples/s) | Low setup friction, local pose inference and no per-call ML billing. Visibility is not accuracy; seeking is approximate and can differ across browsers. |
| FastAPI + OpenCV | Small Python service for bounded uploads, exact decoded review frame extraction and readable geometry/tracking code. Synchronous prototype is simple but not optimized for concurrent workloads. |
| Aspect-corrected 2D geometry with median smoothing | Interpretable angle proxies and candidate cycle detection. The segmentation thresholds are engineering heuristics, never document form standards. |
| Manual bar seed + anchored adaptive template matching | Track a visible plate-hub feature rather than assume the bar is located at a pose shoulder. Preserve original template, constrain search, update from reliable observations and check reverse matching. Tracking can still drift or stop. |
| Reloadable JSON skill plus deterministic evaluator | The agent uses the assigned rules and source citations directly. Repeatable decisions, adjustable rule definitions, no LLM hallucinated cutoffs and no per-video LLM API charges. Not an autonomous LLM coach. |
| Optional human evidence review | Confirm only observable criteria with sufficient evidence. Depth uses plausible manually marked anatomical vertical bands, not exact model joints; outputs are conditional on reviewer quality. |
| Unknown is explicit | No overall safety score. Missing gates, occlusion, absent context or unspecified standard limits cause Cannot assess, rather than invented precision. |

## Scope of the reference

The extraction covers 18 criteria from the supplied reference (reference pages 1–35, combined PDF pages 4–38): 16 per-rep and 2 set-level rules. The skill records source pages and sections, standard, assessability, evidence requirements, result logic, and feedback.

Depth is defined using the hip crease and top of the patella (SQ01, reference pp. 2, 15, 17, 33, 35), not the sign of the pose hip-center minus knee-center measurement. Bar path (SQ02, reference pp. 6, 7, 11) provides a qualitative vertical-target description and no numerical drift tolerance; observed pixel range does not produce an automatic pass or fail. Load-sensitive midfoot alignment and diagnostic angles are treated with comparable caution.

The evaluator reloads the skill per request. Regression tests demonstrate a hypothetical change to the signed-interval boundary changes the result for the same test evidence; the hypothetical standard is not part of the actual supplied reference.

## What was verified

| Test | Observed result |
| --- | --- |
| Windows local integrated UI, supplied sample | 2 rep candidates, 34 findings, 113/119 samples reported one pose, 100% candidate bar coverage. |
| Separate integrated browser test, newly uploaded common sample | 2 rep candidates, estimated bottoms 2.13s and 6.13s, 114/119 one-pose samples, 235/235 post-seed bar candidates. Slight pose differences between runs are expected. |
| Common sample automatic verdicts | 0 meets, 0 does not meet, 34 cannot assess, with measured/descriptive evidence and citation-driven feedback. |
| Bar tracker regression | Reproduced 38/235 candidate coverage with a fixed first-frame template, improved to 235/235 on the supplied sample; visually inspected 15 sampled frames including both bottoms. |
| Deliberately unsuitable clip (ceiling-only crop from the common sample) | MediaPipe unexpectedly reported one pose 119/119 times. Movement detector produced zero complete reps; two set-level unknown findings, no fabricated passes/failures. UI changed to hide overlays when no rep candidate exists. |
| Automated regressions | 8 movement tests, 8 adaptive bar tracker tests, 11 assessment tests passed in the test environment (27 total). Exact frame extraction, UI workflow, production build, mobile layout, report exports and review save/remove wiring were also checked. |
| Render hosted application, newly uploaded common sample | Successful password-protected upload and analysis. 2 rep candidates, 34 findings, 113/119 single-pose samples, estimated bottoms at 2.13s and 6.13s, and 100% candidate bar tracking coverage. All automatic verdicts remained Cannot assess. |

Release preparation: a fresh Linux Python 3.12 virtual environment with the reduced pinned runtime dependencies passed all 27 regression tests. A separate FastAPI test harness (with reconstructed configuration/video-metadata utilities and a minimal static HTML asset) reproduced upload, common-sample assessment, review-frame retrieval, shared-password authentication and idle-file expiry. 
The Docker image was successfully built and deployed on Render. The hosted common-sample upload and analysis flow was verified successfully.

All test artifacts are labeled. The unsuitable video is a deliberately cropped derivative, not a second independent source. Simulated review inputs tested application wiring only; they are not real human judgments about technique and were removed before the final reports. Numeric pose/bar estimates are not ground truth. The common sample's anatomy is partly occluded by the weight plate, so shoulder/torso estimates must be treated accordingly.


## Known limits and what I would change next

- Add independent annotated frames/footage across different lifters, cameras, squat styles and loads; calibrate pose/track error and quantitatively validate rep timing.
- Add person-presence and side-view checks robust to false-positive skeletons. No complete rep is a useful failure signal, not proof the recording is unsuitable.
- Improve automatic bar/plate localization with a trained detector, confidence calibration and reacquisition after occlusion. Reduce manual initialization.
- Introduce calibrated floor/scale tracking for meaningful physical geometry, and evidence-aware review of anatomy rather than trusting generic joints.
- Formalize supported manual review paths and separate observed/estimated/manual provenance in a typed API. Validate client pose data against the uploaded clip more strongly.
- The hosted demo adds shared password protection, a single-video-work lock, file/count capacity limits, and best-effort idle expiry. Add production-grade per-user authorization, request-stream enforcement, quotas, observability, worker cancellation and robust retention before an unrestricted public deployment.
- Broaden validated automatic technique classification only with reliable evidence and expert review. Avoid turning the reference into universal medical advice.

The prototype prioritizes reliable abstention and a working upload-to-feedback loop in the time box. It does not claim automated technique verification for every rule or production readiness.
