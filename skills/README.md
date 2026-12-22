# SquatLens AI — assessment skill

## Source and scope

The skill is a structured, paraphrased extraction from *AI_Engineer_Hiring_Assignment.pdf*, reference pages 1–35 (combined PDF pages 4–38). The reference describes a particular low-bar back-squat teaching method. It is not a universal squat safety checklist or a medical assessment. All findings must distinguish geometry from technique judgments and show uncertainty.

Place `squat_rules.json` under `SquatLens-AI/skills/`. Keep this guide alongside it as `skills/README.md`. Do not hard-code reference criteria into the React UI, pose detector, or barbell tracker.

## How the skill is organized

- `source_document`: reference pagination and scope.
- `agent_instructions`: grounding, evidence handling, abstention and summarization requirements for the embedded assessment agent.
- `engineering_policy`: coordinate choices and evidence-quality requirements which are **not** document-defined coaching thresholds.
- `finding_contract`: output fields expected from the assessment engine.
- `rules`: stable rule IDs, source pages/sections, criteria, evidence gates, evaluation configuration, feedback and limitations.

| Evaluation type | Count | Intended runtime behavior |
|---|---:|---|
| `signed_interval` | 1 | Compare a defensible interval against the skill's configured geometric boundary. |
| `verified_observation` | 6 | Classify only a supported, reliable named observation that meets all evidence requirements. |
| `measurement_only` | 3 | Return descriptive measurements when possible, with `cannot_assess` for compliance. |
| `always_cannot_assess` | 8 | Explain missing view/measurement capability rather than assuming failure. |

There are 16 rep-scope rules and two set-scope rules. The latter are reported once per recording.

## Intended integration

1. Validate the uploaded video; determine whether it is appropriate for the requested analysis. Detect complete repetitions and bottom frames.
2. Track the same visible body side consistently. Keep estimated joints, tracked image features and derived quantities distinct. Use aspect-corrected pixels, preserve frame indices and timestamps, and track missing intervals.
3. Track an actual visible bar end or plate hub independently of the skeleton. Do not relabel the shoulder as a bar or connect unavailable points as if observed.
4. Produce structured measurement evidence and rule-specific quality gates. A gate must be explicitly satisfied, not merely assumed by the agent. Select only observations whose evidence path is implemented and checked.
5. Load the JSON per analysis, iterate the records, and apply each rule's evaluation configuration. Return `cannot_assess` when gates, context, required evidence or an evaluator are missing. For `signed_interval`, the implementation must use the configured boundary/operator and interval; for `verified_observation`, use the configured allowlists. No threshold should be embedded directly in a UI or model prompt.
6. Copy citation metadata from the matched rule. Assemble a finding per rep and criterion, and once per set for set criteria. An optional LLM may rewrite explanations and feedback from the evidence and this skill, but must not invent or alter verdicts, measurements, timestamps or citations. Use the supplied rule feedback as a fallback.
7. Display the three outcome counts separately. Do not average them into a safety score.

### Example (synthetic illustration, not a video test result)

Assume exact depth landmarks were identified reliably in a level side view, the bottom frame is known, and a validated error interval is available. The coordinates are illustrative only:

- Hip crease y = 315 px, top of patella y = 300 px.
- `depth_margin_px` = 15 px (image y increases downward), defensible interval `[10, 20]` px.
- SQ01's configured comparison is strictly greater than 0, so this example would yield `meets_standard` if all required gates passed.
- An interval `[-2, 3]` crosses the boundary and yields `cannot_assess`.
- An interval `[-15, -5]` supports `does_not_meet_standard` if all required gates passed.
- Pose hip and knee centers alone do **not** supply the exact anatomical landmarks or a validated error bound. Record their offset as an estimated proxy and abstain from the source-specific verdict until the evidence is sufficient.

### Why 45 degrees is not a pass/fail number

Reference page 22 (Figure 2-13) shows an unloaded teaching position and describes approximately 45 degrees of torso inclination. Pages 13–14 explain why bar position changes the required inclination. This is context, not an allowable loaded-squat angle range. Similarly, page 19's approximate toe turnout is not a universal numerical tolerance, and the text explicitly discusses load dependence for bar/midfoot alignment on page 8.

## Verify after saving locally

From the project root in PowerShell:

```powershell
python -m json.tool .\skills\squat_rules.json > $null
python -c "import json; s=json.load(open('skills/squat_rules.json', encoding='utf-8')); print(s['skill_id'], s['version'], len(s['rules']))"
```

Expected: `squatlens.reference.low_bar_squat 1.0.0 18`.

## What we have and have not verified

This extraction reviews all 35 reference pages and key figures, and its JSON syntax, unique IDs and reference-to-PDF page mapping have been checked. It does not implement pose tracking, rep detection, independent barbell tracking, quality gates, error calibration, a runtime rule evaluator or the embedded agent. No squat video has been analyzed and no accuracy has been established by this extraction. Integrate and verify the skill on a common sample and a difficult video before claiming a working assessment.
