# How I used AI

AI was used throughout this assignment as a development collaborator. MediaPipe is the application's perception model; the runtime assessment uses a deterministic document-grounded evidence evaluator, not a generative LLM that guesses squat standards.

The Windows workflow and screenshots were run by the developer; regression, separate browser, source-mapping and sampled-frame checks were carried out with AI-assisted tooling. These checks are not independent expert validation.

## Work delegated and checked

| Work delegated to AI | Verification and iteration |
| --- | --- |
| Extract the assigned PDF into a reusable rule schema, cite reference pages and distinguish visually observable criteria from non-observable ones. | Inspected the source and page mapping, and checked the depth definition and lack of a numeric vertical-bar drift threshold. Kept the JSON separate from evaluation code. |
| Propose browser pose inference and backend video processing. | A native Windows Python MediaPipe attempt failed with WinError 4551 because application-control policy blocked a library. Preserved security settings and switched to browser WASM. Verified actual landmarks and exported model outputs. |
| Implement 2D angle proxies, smoothing and rep segmentation. | Ran regression tests and the common video; inspected rep timings, missing samples and angle jump flags. Did not treat model hip/knee centers as exact depth landmarks. |
| Implement bar-hub template tracking. | Used the same real uploaded sample, same seed, and compared the original and revised tracker outputs. Inspected markers across the clip rather than treating coverage as accuracy. |
| Implement the evidence gates and skill-driven assessment. | Checked source links, unknown-result behavior, interval algebra, no-pose handling and rule-change tests. Verified API response and live report on the common sample. |
| Build the React integration and optional manual review. | Ran the actual local upload flow, and a separate browser integration test using the actual model. Tested report export, review mechanics, no-confirmation guard, and a poor-framing input. |

## Meaningful failure caught: fixed bar template stopped tracking too early

The first bar tracker used one fixed template from the manually marked hub. Even though the hub remained visible, its appearance changed through the descent. On the actual common sample the match score fell below the implementation's quality threshold, and tracking stopped after consecutive rejected matches.

- Original run: 38 automatic matches out of 235 subsequent frames (16.2% coverage), 197 unavailable frames.
- Investigation: inspected the downloaded JSON; at approximately 1.30s the match score fell below the 0.70 engineering quality gate, and by 1.47s tracking had stopped.
- Fix: preserve the original anchor, add adaptation from reliable recent image patches, compare competing matches and verify the candidate backward against the previous accepted frame. Keep rejection/gap handling rather than blindly lowering the quality threshold.
- Result: 235/235 subsequent candidate matches on the same file and seed; 15 sampled frames visually checked against the visible hub, including both bottom positions. Eight adaptive-tracking regression tests passed.
- Remaining uncertainty: 100% coverage means every subsequent frame has a candidate, not 100% accuracy. Other plate appearances, occlusions, motion blur and camera shake can still cause failure or drift.

This was a real observed limitation, not a synthetic benchmark or an improvement asserted without checking.

## Additional failure case

A deliberately cropped clip showing ceiling/rack instead of the lifter still generated MediaPipe pose estimates. Rather than trust pose-presence as proof of a person, the app required candidate movement cycles. It found none, returned only set-level unknown findings and was updated to hide pose overlays by default for zero-rep results. This does not guarantee that every bad clip will be rejected.

## Representative development instructions

The following are paraphrases of development requests rather than a complete verbatim transcript:

- "Extract only document rules, attach the exact source reference pages, and identify what a side view cannot establish."
- "Use actual bar-hub tracking and distinguish tracked points, pose estimates, unavailable samples and manual evidence."
- "Do not lower thresholds just to make the sample pass; test the appearance-change failure and preserve uncertainty."
- "Use the rule JSON at runtime, return cannot assess when evidence gates are missing, and test that changing a configured rule changes a synthetic result."
- "Integrate newly uploaded video processing, genuine progress, synchronized overlays, rule citations and optional review; test a difficult recording."

## Ownership statement

The developer should be able to explain the critical path, the geometry and matching algorithms, the evidence gates and the observed failure cases, and should reproduce a live upload (including a new video) before submitting. The generated code and documents are AI-assisted; no claim of expert exercise-science validation, independent human verdicts, or measured production accuracy is made.
