# AI-Assisted CAD & Engineering Drawing Automation
## Prototype Architecture, Demonstration Workflow & Mentor Discussion

---

**Project:** AI-CAD-Engineering-Automation  
**Current Status:** Prototype / Ongoing  
**Current Development Stage:** A8 completed  
**Meeting Objective:** Validate the engineering problem, scope, AI architecture, and next development milestone.

---

---

## Section 1 — Executive Summary

We are investigating whether AI/LLMs can assist with repetitive engineering design and technical-documentation workflows — specifically the translation of natural-language engineering intent into structured, validated engineering drawings.

The core idea is not "replace the mechanical engineer with an LLM." It is:

> **Use AI to propose engineering intent. Use deterministic CAD tools and geometry evidence to verify it. Keep the engineer in control of every decision the system cannot prove.**

The system separates five things that most AI-drawing tools conflate:

| Layer | What it does | Who is responsible |
|---|---|---|
| Geometric truth | Extract facts from the STEP file | Deterministic computation (OCC/FreeCAD) |
| Feature recognition | Identify engineering-relevant geometry | Rule-based algorithms |
| Engineering context | Package trusted observations | Deterministic pipeline |
| AI reasoning | Interpret intent, propose drawing structure | LLM (constrained) |
| Validation & rendering | Verify proposal against evidence; produce drawing | Deterministic pipeline + engineer review |

These five layers are explicitly separated in the current prototype. A1 through A8 have progressively built and tested each one.

---

---

## Section 2 — The Engineering Problem

Engineering workflows contain a class of tasks that are repetitive, time-consuming, and rule-governed but not straightforwardly automatable:

- A CAD model is created. The geometry is complete, but the **drawing decisions are not**: which views to show, which dimensions to call out, which features to annotate, what datum to reference.
- These decisions are made by an engineer, often by applying experience and judgment to the same class of question many times.
- For common prismatic machined parts (plates, brackets, housings), many of these decisions follow recognisable patterns.
- An AI that could reliably propose drawing decisions — and have those proposals checked against actual geometry before any drawing is produced — could reduce the time an engineer spends on routine drawing setup.

The challenge is that LLMs are **not inherently reliable sources of geometric truth.** If a model is told "the plate is 120 mm long" and simply believed, any hallucination or misinterpretation propagates directly into the drawing. Dimensions, tolerances, and feature references on engineering drawings carry real manufacturing consequence.

Therefore, the system we are building does not ask the LLM to measure anything. It asks the LLM to **interpret intent and propose structure**, while the geometry layer provides the facts.

> **`ASSUMPTION`** — We have assumed that the primary near-term use case is 3-axis CNC-machined prismatic parts. This has not been validated against an actual manufacturing team. Mentor guidance needed on scope.

---

---

## Section 3 — What Are We Trying to Build?

**Central statement:**

> *An AI-assisted engineering workflow that converts natural-language requirements into a validated structured drawing specification, while deterministic CAD tools remain responsible for geometry verification and final drawing generation.*

Each component, and its current status:

| Component | Role | Status |
|---|---|---|
| **CAD / STEP file** | Source of geometric truth | `FACT` — STEP import working in FreeCAD via OCC |
| **Geometry inspection** | Extract measurable geometric facts (volumes, bounding boxes, face types, radii) | `FACT` — A1 implemented and tested |
| **Feature recognition** | Identify through-holes, bosses, stepped cylinders from topology | `PROTOTYPE` — works on controlled simple parts; limitations known |
| **Engineering context** | Package trusted observations into structured evidence | `FACT` — A3 produces machine-readable manufacturing observations |
| **LLM** | Interpret engineering intent; propose drawing structure as DrawingSpec JSON | `PROTOTYPE` — currently Mock LLM only; real provider not integrated |
| **DrawingSpec** | Intermediate representation: what should appear on the drawing | `FACT` — schema designed, validated, and tested in A6 |
| **Evidence validator** | Check that LLM proposal is consistent with trusted geometry | `FACT` — implemented and tested in A8; rejects hallucinations |
| **Deterministic renderer** | Convert validated DrawingSpec into FreeCAD/TechDraw drawing artifact | `PROTOTYPE` — works for controlled geometry; known limitations on complex features |
| **Engineer review** | Final authority over ambiguous decisions and engineering assumptions | `ENGINEER REQUIRED` — not automated; by design |

---

---

## Section 4 — Small Complete End-to-End Demonstration

> **This is the most concrete thing to walk through in the meeting.**

We built a controlled reference part in Sprint A4: a machined rectangular plate, defined as the `A4_Prototype_Reference_Plate`. All values below are taken directly from the repository file `reference_part_spec.json`.

**Reference part geometry** (`FACT` — confirmed in A4 spec):

```
Overall dimensions:   120.0 × 80.0 × 20.0 mm
Four corner mounting holes:   Ø10.0 mm through, at (15,15), (105,15), (15,65), (105,65)
One central blind pocket:     60.0 × 40.0 mm, 10.0 mm deep
Corner fillets:               R10.0 mm on outer vertical edges
Material assumption:          Aluminium 6061-T6 (ASSUMPTION — not extractable from geometry alone)
Process assumption:           3-Axis CNC Milling (ASSUMPTION — not extractable from geometry alone)
```

**Engineering request (natural language):**

> *"Prepare a manufacturing drawing for this machined plate. Show the major overall dimensions, the mounting-hole information, the pocket dimensions, and appropriate standard views."*

**End-to-end workflow:**

```
STEP file (reference_part.step)
        │
        ▼  [DETERMINISTIC]
Geometry inspection
→ Bounding box: 120.0 × 80.0 × 20.0 mm
→ Faces: planes, no cylinders on this CAD object (pocket recognition: limited)
        │
        ▼  [RULE-BASED]
Feature recognition
→ Through-hole candidates: H1, H2, H3, H4 (Ø10.0 mm)
→ Pocket: detected from bounding sub-geometry (60.0 × 40.0 × 10.0 mm — confirmed in spec)
        │
        ▼  [DETERMINISTIC]
Trusted engineering observations (A3 output)
→ OVERALL_BOUNDING_DIMENSION_X = 120.0 mm
→ OVERALL_BOUNDING_DIMENSION_Y = 80.0 mm
→ OVERALL_BOUNDING_DIMENSION_Z = 20.0 mm
→ THROUGH_HOLE_GEOMETRIC_OBSERVATION: H1–H4, diameter 10.0 mm
        │
        ▼  [LLM-ASSISTED — currently Mock LLM]
LLM proposes DrawingSpec JSON
→ Views: FRONT (looking down −Z), BOTTOM (side, for thickness)
→ Dimensions: DIM-001 (120.0 mm), DIM-002 (80.0 mm), DIM-003 (20.0 mm)
→ Callout: "4× Ø10.0 THRU"
→ Source references: semantic IDs only (e.g. OVERALL_BOUNDING_DIMENSION_X)
→ No FreeCAD topology indices; no invented tolerances
        │
        ▼  [DETERMINISTIC]
Evidence validator (A8)
→ Cross-checks every dimension against trusted observations
→ Rejects wrong values, invented features, raw topology references, unsupported tolerances
        │
        ▼  [DETERMINISTIC]
Renderer (A7)
→ Resolves semantic IDs to FreeCAD VertexN/EdgeN via dynamic spatial search
→ Creates TechDraw page, views, dimension objects, hole callout
→ Outputs FCStd file
        │
        ▼  [ENGINEER REQUIRED]
Engineer reviews drawing
→ Checks view placement, dimension readability, datum appropriateness
→ Approves or sends back for revision
```

**Observation from A8 end-to-end test (`a8_end_to_end_validation.json`):**

- `VIEW_FRONT`: `PASS` — correctly created with direction `(0.0, 0.0, 1.0)`
- `DIM-001` (120 mm): `NOT_VERIFIED` — attached to correct vertices; display value deferred to GUI render loop (known FreeCAD headless limitation)
- `CALL-001` (hole callout): `UNRESOLVED` — hole semantic resolution requires spatial context for identical-diameter holes (known A7 limitation; safe failure)
- Title block fields: `PASS`

---

---

## Section 5 — Concrete Data Flow Example

This shows the trust boundary in practice.

**Trusted geometric evidence (established deterministically from STEP file):**

```json
{
  "overall": {
    "length_x": 120.0,
    "width_y": 80.0,
    "thickness_z": 20.0
  },
  "holes": [
    { "id": "H1", "diameter": 10.0, "center_x": 15.0, "center_y": 15.0 },
    { "id": "H2", "diameter": 10.0, "center_x": 105.0, "center_y": 15.0 },
    { "id": "H3", "diameter": 10.0, "center_x": 15.0, "center_y": 65.0 },
    { "id": "H4", "diameter": 10.0, "center_x": 105.0, "center_y": 65.0 }
  ]
}
```

**LLM proposal (DrawingSpec excerpt — what the AI is allowed to produce):**

```json
{
  "dimensions": [{
    "dimension_id": "DIM-001",
    "source_reference": { "type": "semantic", "semantic": "OVERALL_BOUNDING_DIMENSION_X" },
    "expected_value": 120.0
  }],
  "callouts": [{
    "callout_id": "CALL-001",
    "feature_id": "HOLE-H1",
    "displayed_text": "4× Ø10.0 THRU"
  }]
}
```

**Critical boundary:**

> The LLM does **not** determine whether the part is 120 mm long.
>
> The geometry extraction layer establishes that fact (`OVERALL_BOUNDING_DIMENSION_X = 120.0 mm`).
>
> The LLM proposes: "Show overall length."
>
> The validator verifies: `AI says 120.0 mm. Evidence says 120.0 mm. ✓ PASS`
>
> If the AI had proposed 130.0 mm: `REJECT — Wrong dimension OVERALL_BOUNDING_DIMENSION_X: 130.0 != 120.0`

---

---

## Section 6 — Safety and Trust Boundary

```
              ENGINEER
                  │
    Natural-language engineering request
                  │
                 LLM
                  │  (proposes DrawingSpec JSON — no FreeCAD API access)
             DrawingSpec
                  │
     ┌────────────────────────┐
     │   VALIDATION LAYER     │
     │  ─────────────────     │
     │  Schema Validation     │
     │  Evidence Validation   │
     └────────────────────────┘
                  │  (if REJECT → pipeline blocked; LLM output discarded)
     Deterministic Renderer (A7)
                  │
              FreeCAD
                  │
          Engineering Drawing
                  │
           ENGINEER REVIEW
```

**Rejection cases proven in A8 (all verified from `ai_rejection_tests.md`):**

| Case | What the AI tried | Result |
|---|---|---|
| **Wrong dimension** | Claimed length = 130.0 mm; evidence says 120.0 mm | `REJECT` |
| **Nonexistent feature** | Referenced `HOLE-H99`; only H1–H4 exist | `REJECT` |
| **Unsupported tolerance** | Invented `±0.1 mm` without engineer-review flag | `REJECT` |
| **Raw topology reference** | Attempted to supply `Edge99` directly | `REJECT` |
| **Valid assumption** | Proposed datum assumption, explicitly flagged `requires_engineer_review: true` | `PASS` (assumption accepted) |
| **Ambiguous geometry** | Requested hole callout where 3 identical-diameter holes exist with no spatial context | `AMBIGUOUS` (resolver safely refused) |

`FACT` — All six cases are implemented as automated unit tests in A8 and pass.

---

---

## Section 7 — What We Have Actually Proven

These are capabilities confirmed by implementation and test evidence. Nothing is overstated.

---

### A1 — STEP Geometry Inspection `FACT`

- STEP files can be imported into FreeCAD and inspected headlessly
- Face types (Plane, Cylinder, Cone, Sphere, Torus) are classified for every face
- Edge types (Line, Circle, Ellipse, BSpline, Bezier) are classified for every edge
- Bounding box, volume, surface area, and centre of mass are extracted numerically
- Identical-radius cylindrical face groups are detected (candidate for holes)
- Parallel planar face groups are detected
- Output is machine-readable JSON
- **12 automated tests passing**
- *Limitation noted in A1 report*: Face indexing is iteration-based. Topological hashes would be more robust for downstream matching.

---

### A2 — Controlled Feature Recognition `PROTOTYPE`

- Through-hole candidates correctly identified on controlled test parts (2 holes → 2 candidates; precision 1.00, recall 1.00 on Part_A)
- Boss candidates identified (recall 1.00 on Part_B; precision 0.25 due to false positives)
- Stepped cylindrical regions identified (precision 1.00, recall 1.00 on Part_C)
- Recognition rules are documented and rotation-invariant (uses dot-product axis checks)
- **9 automated tests passing**
- *Known limitations*: Blind holes not reliably detected without additional graph traversal. Fillets degrade detection. Boss on curved surface not supported. The A2 report explicitly states these as limitations.

---

### A3 — Manufacturing Geometry Observations `FACT`

- Observations differentiated into three levels: geometric fact, geometric observation, and engineering decision. Level 3 (decisions) are deliberately not generated.
- Bounding dimensions extracted with explicit "NOT stock dimensions" caveat
- Parallel plane separations extracted with "NOT automatically thickness" caveat
- Feature detection is rotation-invariant and translation-invariant (proven on Part_A Base vs Rotated_Z90 vs Translated — all return 2 through-hole observations)
- Hole diameters numerically verified (10.0 mm and 16.0 mm on Part_A)
- Boss and stepped-cylinder observations produced for respective test parts
- **8 automated tests passing**

---

### A4 — Reference Drawing Workflow `PROTOTYPE`

- A controlled reference part was created: 120 × 80 × 20 mm plate, 4× Ø10.0 mm through-holes, 60 × 40 × 10 mm blind pocket, R10.0 mm fillets
- FreeCAD TechDraw drawing page created with three views (FRONT, BOTTOM, ISOMETRIC)
- Drawing specification JSON created, explicitly distinguishing `DETERMINISTIC` dimensions from `PROTOTYPE_ENGINEERING_ASSUMPTION` datums
- Datum A (bottom face) explicitly labelled as `PROTOTYPE_ENGINEERING_ASSUMPTION` — not extracted from geometry, requires engineer decision
- **6 automated tests passing**

---

### A5 — TechDraw Dimensioning Technical Spike `PROTOTYPE`

- Dimension objects (DIM-001 to DIM-004) successfully attached to TechDraw drawing in FreeCAD via spatial coordinate search rather than hardcoded topology indices
- Dimension attachment survives part translation (verified)
- Dimension attachment survives parameter change (length 120 → 150 mm; resolver found new vertices)
- Overall bounding dimensions: `RELIABLE`
- Hole diameter callout: `CONDITIONALLY RELIABLE`
- Pocket depth: `FRAGILE` (hidden internal vertices project poorly)
- *Critical finding*: Hard-coded topology indices (`Vertex1`) are fragile. They change when fillets or features are modified. Spatial coordinate searching is more robust but scales poorly to complex organic geometry.
- *Critical finding*: TechDraw dimension measurement values (`Measure`) are not accessible in headless (no-GUI) mode — they require the FreeCAD GUI render loop. Attachment status is verifiable headlessly; numeric value is not.
- **3 automated tests passing**

---

### A6 — DrawingSpec + Traceability `FACT`

- Formal DrawingSpec JSON schema designed and implemented
- Schema separates semantic identity (`HOLE-H1`, `OVERALL_BOUNDING_DIMENSION_X`) from fragile implementation references (`Vertex1`, `Edge14`)
- Every element must declare an explicit `automation_status`:  
  `DETERMINISTIC`, `RULE_BASED`, `PROVEN_IN_A5`, `PROTOTYPE_ASSUMPTION`, `ENGINEER_REQUIRED`, `NOT_AUTOMATED`, `UNRESOLVED`
- Schema validator rejects invalid automation_status values
- Traceability chain: `Dimension → Semantic Feature → Automation Status → Implementation Reference`
- Pocket dimension (`POCKET_BOUNDING_X`) correctly marked `NOT_AUTOMATED` / `UNRESOLVED` in implementation reference
- Invalid schema (missing `metadata`) correctly rejected with explicit error message
- **6 automated tests passing**

---

### A7 — Deterministic Renderer + Semantic Resolver `PROTOTYPE`

- End-to-end rendering: DrawingSpec JSON → FreeCAD TechDraw page → FCStd output
- Three views created: FRONT `(0,0,1)`, BOTTOM `(0,-1,0)`, ISOMETRIC `(1,1,1)` — directions verified against spec
- Overall bounding dimensions (DIM-001, DIM-002, DIM-003) resolved and attached dynamically
- Non-existent feature reference (`HOLE-NONEXISTENT`) safely returns `UNRESOLVED` — renderer not called
- Resolver hardened in A7.1: duplicate identical-diameter holes without spatial context return `AMBIGUOUS` (not a silent wrong attachment)
- Translation and rotation of parts: bounding-box resolver survives both
- Parameter change (120 → 150 mm length): resolver correctly finds new vertices
- Pocket dimensions (`DIM-004` to `DIM-006`): safely marked `UNRESOLVED` (no internal pocket resolver implemented yet)
- GUI verification confirmed: opening FCStd file in FreeCAD shows views and bounding dimensions attached visually
- *Known limitations*: Automatic label placement overlaps without a layout engine. Pocket depth resolution is not implemented.
- **9 automated tests passing** (3 renderer tests + 6 resolver robustness tests)

---

### A8 — Constrained LLM → DrawingSpec → Validation → Renderer `PROTOTYPE`

- End-to-end pipeline implemented: `LLM → DrawingSpec → EvidenceValidator → A7 Renderer`
- **Mock LLM provider** (`MockLLMProvider`) generates controlled DrawingSpec proposals in multiple modes
- Evidence validator checks proposals against trusted A4 geometry evidence
- Six rejection/acceptance cases implemented and tested as automated tests (Cases A–F)
- `100% schema_validity_rate`, `100% evidence_consistency_rate`, `100% unsupported_claim_rejection_rate` — confirmed in `ai_vs_reference_comparison.json` for `valid_output` mode
- **6 automated tests passing**
- **`IMPORTANT`**: The current LLM is a Mock. It does not call any external API. No real LLM provider (Gemini, GPT, Claude, Grok, or any other) is integrated. This is intentional — the mock allows the pipeline contracts to be tested without external dependencies.

---

### Cumulative Test Count

| Sprint | Tests |
|---|---|
| A1 | 12 |
| A2 | 9 |
| A3 | 8 |
| A4 | 6 |
| A5 | 3 |
| A6 | 6 |
| A7 | 9 |
| A8 | 6 |
| **Total (A1–A8)** | **59** |

*A0 (toolchain setup) adds additional tests not counted here. The A7 report references "44 prior tests passed" (A1–A6), consistent with this count.*

---

---

## Section 8 — What We Have Not Yet Proven

These are honest limitations. They are not failures; most are intentionally outside the current scope.

| Limitation | Status |
|---|---|
| Real LLM provider integration | `NOT YET PROVEN` — MockLLMProvider only. No API calls to any real model. |
| General arbitrary industrial parts | `NOT YET PROVEN` — System validated on 3 controlled test parts and 1 reference plate |
| Complex organic geometry (B-splines, fillets, compound curves) | `NOT YET PROVEN` — RetroPad part (the only real-world STEP used) produced zero detected features |
| Blind-hole recognition | `NOT YET PROVEN` — A2 explicitly identifies this as an unsolved limitation |
| Pocket dimension resolution in renderer | `NOT YET PROVEN` — Pocket bounding dimensions marked UNRESOLVED in all A7/A8 outputs |
| Automated datum selection | `NOT YET PROVEN` — Datum A is an engineering assumption; currently always requires engineer decision |
| GD&T / tolerancing | `NOT YET PROVEN` — AI-proposed tolerances are rejected; no tolerance framework built |
| Automatic dimension label placement without overlap | `NOT YET PROVEN` — Overlap occurs in all current headless renderings |
| Engineering standards compliance (ISO 128, ASME Y14.5, etc.) | `NOT YET PROVEN` — No standard compliance framework exists |
| Production deployment | `NOT YET PROVEN` — Single-machine prototype only |
| Large-scale evaluation on real engineering parts | `NOT YET PROVEN` — No evaluation dataset beyond controlled test geometry |
| Agent architecture | `NOT YET PROVEN` / `NOT YET DECIDED` — see Section 9 |
| Fine-tuning | `NOT YET PROVEN` / `NOT YET DECIDED` — see Section 10 |
| End-to-end numeric dimension value verification | `NOT YET PROVEN` — FreeCAD headless mode limitation prevents reading computed display values |

---

---

## Section 9 — The Architectural Question: Do We Actually Need an Agent?

This is one of the most important decisions the mentor can help with.

### Option A — LLM + Deterministic Pipeline

```
Engineering Request
        │
       LLM
        │  (single call — interprets request, produces DrawingSpec)
   DrawingSpec
        │
   Validator
        │
   Renderer
        │
Engineering Drawing
```

This is the architecture we have prototyped in A8. The LLM makes one call, given the engineering request and the trusted geometry evidence. It proposes drawing structure. The deterministic system validates and renders.

**Appropriate when:** the drawing specification is sufficiently determinable from the geometry and a single well-structured prompt. The engineer's input is known upfront. The workflow is relatively linear.

---

### Option B — Agentic Workflow

```
Engineering Request
        │
      Agent
        │
  ┌─────┴─────┐
  Inspect     Clarify
  evidence    with engineer
  │           │
  Choose tools
  │
  Iterate → Reason → Revise → Generate DrawingSpec
        │
   Validator
        │
   Renderer
```

An agent could: call geometry inspection tools, ask the engineer for clarification, revisit earlier decisions, handle multi-step reasoning.

**Appropriate when:** the workflow actually requires multi-step reasoning, dynamic tool selection, clarification questions, or iterative revision.

---

### Why we are raising this question

We should not add agent complexity simply because the project involves AI. The agent is justified only if the engineering workflow genuinely requires:

- Tool selection: Does the system need to choose what to inspect next?
- Clarification: Does it need to ask the engineer for missing information mid-process?
- Iteration: Does a rejected DrawingSpec need to be revised and resubmitted multiple times?
- Planning: Does the drawing require multi-step design decisions that depend on earlier outputs?

If the target workflow is "given a well-defined part and a well-defined request, produce a drawing," then an LLM + deterministic pipeline may be sufficient.

If the target workflow is "given a vague engineering requirement, reason about multiple candidate approaches, gather additional data, ask clarifying questions, and converge on an appropriate drawing," then an agent begins to be justified.

> **Question for mentor (Q12, Q13):** Is an agent actually necessary for the target engineering use case you have in mind? Or is a single structured LLM call with trusted geometry context sufficient?

---

---

## Section 10 — LLM Strategy: When Does Fine-Tuning Become Justified?

We have not established that fine-tuning is necessary. The current prototype uses a mock LLM, and we have not yet run any real LLM against the pipeline.

Before deciding on fine-tuning, we should understand what kind of problem we are actually solving:

| Problem type | Likely solution |
|---|---|
| The LLM does not know engineering drawing standards | Provide examples in the prompt; or use RAG to retrieve relevant standards |
| The LLM misinterprets the geometry context | Improve the structured prompt; provide clearer evidence format |
| The LLM generates invalid JSON DrawingSpec format | Constrained decoding / schema-enforced generation |
| The LLM cannot reason about multi-step drawing decisions | Tool-calling, agentic orchestration |
| The LLM frequently proposes the wrong features for a class of part | RAG over engineering examples, or fine-tuning on validated DrawingSpec pairs |
| The LLM behaviour is inconsistent across equivalent requests | Structured prompting, temperature control, or fine-tuning |

The decision to fine-tune should be made only **after** we have:
1. Integrated a real LLM provider
2. Run it against real engineering requests
3. Identified specific, repeatable failure modes that cannot be addressed with better prompting

> **`FUTURE WORK`** — Fine-tuning has not been explored. It is not assumed to be required.

> **Question for mentor (Q16):** At what point would fine-tuning be justified for an engineering drawing assistance system?

---

---

## Section 11 — Questions for the Mentor

### Group A — Product / Problem Definition

1. What exact engineering workflow should we target first?
2. What repetitive engineering task provides the highest practical value in your experience?
3. Should the prototype focus on: drawing generation, drawing interpretation, design assistance, manufacturing planning, or another workflow?
4. What would you consider a successful final demonstration for this project?

### Group B — Engineering Scope

5. Should we initially restrict the system to 3-axis CNC-machined parts?
6. Should we restrict the first prototype to prismatic mechanical components?
7. Which features should be prioritised? (holes / pockets / bosses / slots / chamfers / fillets)
8. Should tolerances and GD&T be included now, or explicitly postponed?
9. Which engineering decisions should always require human approval?
10. Should datum selection always remain an engineer-approved decision?

### Group C — AI Architecture

11. Should the LLM reason directly about geometry, or should it operate only on structured engineering observations produced by the deterministic layer?
12. Is an agent actually necessary for the target use case?
13. Would LLM + deterministic tool pipeline be sufficient?
14. Should the model be allowed to request additional geometry information during a session?
15. Should the system ask the engineer clarification questions when geometry evidence is insufficient?
16. At what point would fine-tuning become justified over prompting, RAG, and tool use?

### Group D — Data / Evaluation

17. What should the ground truth be for evaluating the system?
18. What types of engineering parts should be in the evaluation set?
19. How many representative examples are needed for a meaningful evaluation?
20. What should the primary success metric be?
21. Feature recognition accuracy on known geometry?
22. Drawing correctness against a reference human drawing?
23. Requirement-to-drawing traceability completeness?
24. Engineer acceptance / time reduction?

### Group E — Output / Product

25. Should the final system output FreeCAD FCStd, PDF, DXF, DrawingSpec JSON, or a combination?
26. Should an engineer approve the DrawingSpec before rendering is triggered?
27. Should the final drawing always require human sign-off?
28. What level of automation would actually be useful in a real manufacturing or design team?

---

---

## Section 12 — Top 7 Questions for the Meeting

> The following questions are the highest-priority discussion items. If time is limited, these are the ones that most directly affect every subsequent architectural decision.

---

### ❶ What exact engineering workflow should we optimise for first?

*Drawing generation? Drawing interpretation? Design assistance? Something else? The answer defines the entire scope.*

---

### ❷ What part and feature scope should the first real prototype support?

*Prismatic parts only? Specific feature types only? Should we start with one class of part (e.g., flat plates with holes) and prove the workflow end-to-end before expanding?*

---

### ❸ Do we actually need an agent, or is LLM + deterministic tool pipeline sufficient?

*The difference in complexity is significant. An agent is only justified if the workflow genuinely requires multi-step reasoning, clarification, or iteration.*

---

### ❹ Should the LLM reason about geometry directly, or only operate on trusted structured observations?

*If the LLM is given raw geometry and invents facts, the drawing could be wrong. If it only operates on pre-verified structured observations, it can still be expressive but is constrained to the evidence. The current prototype takes the second approach.*

---

### ❺ When would fine-tuning be justified compared with prompting, RAG, and tool use?

*We have not run a real LLM yet. Should we first exhaust prompting and structured context before considering fine-tuning?*

---

### ❻ What evaluation metric would convince you that this prototype is genuinely useful?

*Not just "does it produce a drawing" but: what correctness standard would you trust? How many cases? What types of parts?*

---

### ❼ What would you consider a successful final demonstration?

*A specific deliverable that a mentor, colleague, or customer could evaluate and say: yes, this is useful.*

---

---

## Section 13 — Proposed Next Milestone

> **`PROPOSED — PENDING MENTOR FEEDBACK`**

Build a small real-world proof-of-concept around **one narrowly defined engineering workflow**.

**Proposed input:**

```
STEP file of a simple prismatic CNC-machined part
+
Natural-language engineering drawing request
```

**Proposed process:**

```
Deterministic geometry evidence
    +
Real LLM call (first integration of an actual LLM provider)
    +
DrawingSpec generation
    +
Evidence validation
    +
Deterministic FreeCAD rendering
```

**Proposed output:**

```
Validated engineering drawing (FCStd / PDF)
```

**Proposed evaluation criteria:**

- Geometric facts in the drawing are correct (match extracted geometry)
- Requested dimensions are present and correctly sourced
- Requested features are correctly referenced
- Unsupported claims were rejected (not silently passed)
- Ambiguous cases were flagged, not guessed
- Drawing was generated successfully and is viewable

**Stated clearly:**

> The exact scope — the part, the feature vocabulary, the LLM provider, and the evaluation ground truth — will be determined after mentor feedback.

---

---

## Section 14 — Development Roadmap After Mentor Feedback

The following steps are decision-driven. No sprint is planned until mentor guidance clarifies the architectural and scope decisions.

```
STEP 1 — Finalise target engineering use case
          (what workflow, what part class, what output)

STEP 2 — Define supported part and feature scope
          (which features; what limits)

STEP 3 — Define evaluation dataset and ground truth
          (how many parts; what metric counts as correct)

STEP 4 — Determine architecture
          (LLM-only / tool-using LLM / agent)

STEP 5 — Integrate a real LLM provider
          (first external API call; test on reference part)

STEP 6 — Run controlled evaluation on defined dataset
          (measure against ground truth)

STEP 7 — Expand feature coverage
          (pocket resolution; blind holes; more part types)

STEP 8 — Introduce human-in-the-loop engineer review
          (structured approval flow for ambiguous cases)

STEP 9 — Measure practical usefulness
          (time saved; errors caught; engineer confidence)

STEP 10 — Only then: consider productionisation
```

---

---

## Section 15 — One-Page System Summary

```
┌─────────────────────────────────────────────────────────────────┐
│                     ENGINEERING REQUEST                          │
│                (natural language, from engineer)                 │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                    TRUSTED CAD EVIDENCE                          │
│         (deterministic extraction from STEP geometry)           │
│    bounding dimensions / hole diameters / feature topology       │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                   AI / LLM INTERPRETATION                        │
│      (proposes drawing structure in DrawingSpec JSON format)     │
│            does NOT measure geometry directly                    │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                        DRAWINGSPEC                               │
│       (structured intermediate representation: what views,       │
│        what dimensions, what callouts, what annotations)         │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                        VALIDATION                                │
│          Schema check + Evidence consistency check               │
│     Wrong dimension? → REJECT                                    │
│     Invented feature? → REJECT                                   │
│     Unsupported tolerance? → REJECT                              │
│     Topology bypass attempt? → REJECT                            │
└────────────────────────────┬────────────────────────────────────┘
                             │ (only if PASS)
┌────────────────────────────▼────────────────────────────────────┐
│               DETERMINISTIC CAD RENDERING                        │
│          (FreeCAD / TechDraw; no AI involvement)                 │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                     ENGINEER REVIEW                              │
│            (final authority on all decisions)                    │
└─────────────────────────────────────────────────────────────────┘
```

---

**CURRENT STATUS:**  
Architecture prototype validated on controlled geometry (120 × 80 × 20 mm machined plate, 4 through-holes). End-to-end pipeline demonstrated with Mock LLM. 59 automated tests passing across A1–A8.

**NEXT DECISION:**  
Define the first real engineering use case. Integrate a real LLM. Evaluate on real geometry.

---

> **AI PROPOSES.**  
> **DETERMINISTIC SYSTEMS VERIFY.**  
> **ENGINEER APPROVES.**

---

---

## Section 16 — Mentor Feedback → Decision Log

*To be completed during or immediately after the meeting.*

| Question / Decision | Mentor Guidance | Impact on Architecture | Action |
|---|---|---|---|
| | | | |
| | | | |
| | | | |
| | | | |
| | | | |
| | | | |
| | | | |
| | | | |
| | | | |
| | | | |

---

---

## Appendix — Internal Factual Audit

*This section records the factual verification performed before writing this document. It is for internal use and does not need to be presented to the mentor.*

### Claims verified directly from repository files

| Claim | Source file | Status |
|---|---|---|
| Reference part: 120 × 80 × 20 mm | `A4/examples/reference_part_spec.json` | VERIFIED |
| Four holes: Ø10.0 mm, at (15,15), (105,15), (15,65), (105,65) | `A4/examples/reference_part_spec.json` | VERIFIED |
| Pocket: 60 × 40 × 10 mm blind | `A4/examples/reference_part_spec.json` | VERIFIED |
| A1 FreeCAD version: 1.1.3 | `A1/reports/step_geometry_report.md` | VERIFIED |
| RetroPad part: 32.058 × 28.416 × 14.474 mm bounding box | `A1/reports/step_geometry_report.md` | VERIFIED |
| A2 boss precision 0.25, recall 1.00 | `A2/reports/feature_recognition_report.md` | VERIFIED |
| A3 rotation invariance test passes | `A3/reports/manufacturing_observation_report.md` | VERIFIED |
| A5 overall status: CONDITIONALLY RELIABLE | `A5/reports/dimension_validation.json` | VERIFIED |
| A5 pocket depth: FRAGILE | `A5/reports/techdraw_dimensioning_report.md` | VERIFIED |
| A7 resolver: AMBIGUOUS on duplicate holes | `A7/reports/resolver_robustness_report.md` | VERIFIED |
| A8 LLM: MockLLMProvider only | `A8/scripts/llm_provider.py` | VERIFIED |
| A8 validation cases A–F | `A8/reports/ai_rejection_tests.md` | VERIFIED |
| A8 validation metrics: 100% | `A8/reports/ai_vs_reference_comparison.json` | VERIFIED |
| 59 total test methods A1–A8 | Counted from all test files | VERIFIED |

### Claims removed from document (not supported by repository)

| Claim that was NOT included | Reason |
|---|---|
| "53 tests passing" (as originally stated in prompt) | Prompt figure appears to reflect the state after A7 (A1–A7 = 53). After A8 adds 6 more, total is 59. Document uses verified count of 59. |
| Gemini / GPT / Claude integration | No evidence in any source file; MockLLMProvider only |
| Fine-tuning performed | No evidence; explicitly noted as future work |
| Agent architecture implemented | No agent code exists; A8 is a linear pipeline |
| Production deployment | No deployment infrastructure in repository |
| GD&T framework | No tolerance framework; AI tolerance proposals are rejected |
| Pocket dimension resolution working | A7/A8 outputs show pocket dimensions as UNRESOLVED |
| Blind-hole recognition working | A2 report explicitly states limitation |

### Prototype-only capabilities (not claimed as production-ready)

- Feature recognition: works on 3 controlled STEP models; fails on complex organic geometry (RetroPad: 0 features detected)
- Semantic resolver: works on bounding dimensions and simple hole callouts; pocket dimensions and arbitrary geometry: UNRESOLVED
- Headless dimension value verification: not possible in current FreeCAD setup (GUI render loop required)

---

*Document prepared for mentor meeting. Repository: AI-CAD-Engineering-Automation. Development stage: A8 completed.*
