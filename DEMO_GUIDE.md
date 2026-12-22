# 15-minute assignment review

## First five minutes — product pitch

**Problem:** A recreational lifter or coach may record a set, but manually reviewing rep bottoms, bar movement and reference criteria takes time. Generic AI fitness advice is difficult to audit.

**Value:** SquatLens makes a side-view clip reviewable: rep candidates, evidence overlays, source-linked findings and clear limits. It speeds up inspection and directs the user's attention to evidence; it does not replace qualified coaching or medical advice.

**Customer discovery:** A prospective coach might value reducing review time per client. Ask whether their bottleneck is finding relevant moments, documenting observations or consistent feedback. Validate time saved and reviewer agreement before making commercial efficacy claims.

## Next ten minutes — live demo

1. **0–2 min:** Upload the supplied common MP4 from scratch; show genuine upload and pose progress. Mark the visible hub.
2. **2–4 min:** Play the annotated result. Pause at candidate bottoms near 2.13s / 6.13s. Explain amber pose estimate, teal image-match candidate and white manual seed. Turn overlays off/on. Show bar path, candidate coverage and angle jump flags.
3. **4–6 min:** Open SQ01 and SQ02 findings, show source reference pages, measurements and missing evidence. Explain why all automatic verdicts can be Cannot assess without the necessary manual/contextual verification.
4. **6–7 min:** Review a criterion only if the actual evidence is clear (e.g., visible sole contact across the complete rep). Leave any uncertain result unknown. Show exact decoded review frame, manual provenance, and download the report.
5. **7–8 min:** Open `skills/squat_rules.json`. Explain that the evaluator reloads it every time. Show `test_rule_change_reloads_from_file` as a controlled hypothetical test; if asked to change an actual rule during the call, change it deliberately, update version/source metadata as appropriate, reassess and restore the original afterwards.
6. **8–9 min:** Upload the unsuitable ceiling-only crop or a fresh difficult recording. Demonstrate zero rep output when appropriate. Explain the false-positive pose limitation; never guarantee rejection of every difficult clip.
7. **9–10 min:** Show the original tracker failure vs. adaptive fix, evidence files and what remains unverified.

## Questions to rehearse

- **Why did you use MediaPipe in the browser?** Native Windows application-control issue, available local WASM, no metered model API; backend handles reliable file decode and tracking.
- **How do you calculate a knee angle?** Convert normalized points to x/y pixels with the correct aspect ratio; angle from the hip–knee and ankle–knee vectors via their normalized dot product. Handle unavailable or degenerate vectors and disclose 2D limitations.
- **How do you detect repetitions?** Hysteresis/state-machine segmentation driven by smoothed knee-flexion proxy and standing/active cycles. Decide bottom from hip relative to ankle proxy; this is a candidate not exact anatomy. Thresholds are segmentation settings, not standards.
- **Why not use an LLM for pass/fail?** Rules and evidence are explicit, reproducible and reloadable. A language model could summarize findings but should not create evidence or override the rules.
- **Why are automated findings unknown?** Low-resolution/occluded anatomy, unverified camera alignment, missing load context, qualitative criteria and no stated numeric tolerance. Unknown is an honest decision, not a failed squat or a validated form score.
- **What if the bar tracking is wrong?** Show the tracker candidate, coverage and gaps rather than guarantee truth; use exact frame review. The adaptive approach was a deliberate response to the first-frame template failure.
- **What would you do with more time?** Label independent videos, calibrate uncertainty, add validated visual gates/detectors, improve worker/cancellation/privacy and build a coach feedback loop.

## Before submission

- Repeat the common clip on your own running app. Export the actual report after review; if no real manual review is performed, keep all unknowns.
- Repeat the unsuitable clip. Use a genuinely independent difficult clip as an additional test if time permits.
- Check that a clean clone launches using documented environment/setup instructions.
- Report your actual active time, code and model choices, real tests and any unverified pieces.
- Make sure the repo does not contain secrets, uploaded private footage, `.venv`, `node_modules` or unnecessary generated binaries. Keep evidence you are authorized to share and include source attribution.
