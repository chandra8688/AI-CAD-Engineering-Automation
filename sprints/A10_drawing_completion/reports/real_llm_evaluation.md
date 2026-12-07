# A10 Real-LLM Evaluation (live Gemini)

Date: 2026-12-07. Provider `real` (Gemini), `--max-repair-attempts 2`, temperature 0,
the A10 vocabulary: positions, pitch, step, boss/slot sizes and notes.
Outputs: `demo_outputs_a10_real_a4/`, `demo_outputs_a10_real_stepped_block/`,
`demo_outputs_a10_real_feature_plate/`.

## Result

| Part | Validator rounds | Final model | Dimensions proposed (full vocabulary) | Drawing |
|---|---|---|---|---|
| A4 plate | 3 (REJECT, REJECT, PASS) | gemini-3.5-flash-lite | 10 / 10 + callout + R10 note | COMPLETE_VERIFIED, 12/12, 1:1, layout PASS |
| A9 stepped block | 1 (PASS) | gemini-3.5-flash-lite | 7 / 7 + callout | COMPLETE_VERIFIED, 8/8, 1:1, layout PASS |
| A10 feature plate | 3 (REJECT, REJECT, PASS) | gemini-3.5-flash | 12 / 12 + optional `HOLE_PITCH_Y` + callout + chamfer note | COMPLETE_VERIFIED, 15/15, 1:1, layout PASS |

Every accepted proposal used only evidence values. None of the rejections involved a wrong
engineering value. The model used every new semantic correctly: the slot located from its end-arc
centre, MAX datums, boss/slot sizes, the chamfer note text, and an optional hole pitch (H1 to H2,
40 mm, measured 40.000 on the drawing).

## Rejections (all fail-closed, all repaired by the feedback loop)

| Part | Round | Validator reason | Cause |
|---|---|---|---|
| A4 | 0 | `POSITION_HINT_INVALID ... must provide numeric center_x and center_y` | Most likely quoted hint values (the round-0 raw response was overwritten by later rounds) |
| A4 | 1 | `Wrong dimension OVERALL_BOUNDING_DIMENSION_X: 120.0 != 120.0` | `expected_value` sent as the string `"120.0"` |
| Plate | 0 | `POSITION_HINT_INVALID ...` | As A4 round 0 |
| Plate | 1 | `Wrong callout size HOLE-H1: nominal_size 6.0 != 6.0` | `nominal_size` sent as the string `"6.0"` |

**Root cause:** the prompt's JSON skeleton showed every numeric field as a quoted placeholder
(`"expected_value": "<the exact trusted value ...>"`), so the model copied the string type.

## Other gaps found

- The skeleton listed only the TOP and FRONT views, with no material and no `notes`. Gemini
  therefore dropped the isometric view and `metadata.material_assumption`.
- Gemini set `requires_engineer_review: false`. Before this evaluation, that removed the
  "AI-PROPOSED: ENGINEER REVIEW REQUIRED" note from the sheet.
- Latency: `gemini-3.5-flash` / `gemini-3.6-flash` often hit the fixed 60 s client read
  timeout (about 5k thinking tokens on this prompt). Each such call then fell through to
  flash-lite after about 2 minutes. Run times were 383 s, 133 s and 288 s.

## Fixes made

1. **Prompt skeleton** uses real numbers (`0.0`) for numeric fields and states that they must be
   JSON numbers. It also declares the ISO view and includes `metadata.material_assumption`,
   title-block units/status and a `notes` example.
2. **Validator reasons** name the type problem, which the repair loop feeds back to the model:
   - `expected_value must be a JSON number, got str '120.0'`;
   - `nominal_size must be a JSON number ...`;
   - hint values are quoted back.

   The validator stays strict: strings are still rejected.
3. **Renderer notes**:
   - The material comes from the trusted evidence.
   - The AI-PROPOSED review label is always printed; the model cannot switch it off.
4. **`GEMINI_REQUEST_TIMEOUT`** environment variable (default 60 s) lets the larger models finish.

The three saved Gemini proposals were re-rendered offline after fix 3, with no new LLM call.
Their sheets now show the material and the review label. They still have no isometric view,
because the original proposals did not declare one.

Regression tests: `TestLiveRunFindings`, `TestProviderTimeout` and
`test_non_numeric_expected_value_rejected_with_clear_reason` in
`tests/test_a10_drawing_completion.py`.

## Re-run after the fixes (v2)

Same parts and settings, plus `GEMINI_REQUEST_TIMEOUT=180`. Outputs are in
`demo_outputs_a10_real_v2_a4/`, `demo_outputs_a10_real_v2_stepped_block/` and
`demo_outputs_a10_real_v2_feature_plate/`.

| Part | Validator rounds | Model / call latency | Proposal | Drawing | Total run |
|---|---|---|---|---|---|
| A4 plate | 1 (PASS) | gemini-3.5-flash, 21.1 s | 10 / 10 dims, callout, R10 note, TOP/FRONT/ISO, material | COMPLETE_VERIFIED 12/12, 1:1 | 26.6 s |
| A9 stepped block | 1 (PASS) | gemini-3.5-flash, 22.9 s | 7 / 7 dims, callout, TOP/FRONT/ISO, material | COMPLETE_VERIFIED 8/8, 1:1 | 28.5 s |
| A10 feature plate | 1 (PASS) | gemini-3.5-flash, 28.7 s | 12 / 12 dims, callout, chamfer note, TOP/FRONT/ISO, material | COMPLETE_VERIFIED 14/14, 1:1 | 36.0 s |

- Every proposal passed the validator on the first round.
- The first-choice model answered on its first attempt each time, with no timeout and no
  fall-through to flash-lite.
- Total run time fell from 133–383 s to 27–36 s.
- Each proposal declared the ISO view and carried the evidence material.
- This time the model did not add the optional hole pitch, which is allowed.

## Not yet done

- Two samples per part at temperature 0. This is not a statistical evaluation.
