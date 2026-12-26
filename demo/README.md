# Local verification demo (NOT a formal case answer)

This folder holds artifacts from running the skill end-to-end on a **real,
open-access paper** — *Attention Is All You Need* (Vaswani et al., NIPS 2017,
arXiv:1706.03762) — to verify the pipeline works. It is a demonstration, not one
of the organizer's three fixed cases (those are provided by the platform at
runtime).

## Contents

- `presentation.pptx` — editable 10-slide deck (title / problem / method×2 /
  evidence×4 / conclusion / limits), default academic theme.
- `preview.pdf`, `previews/slide-NN.png` — **schematic** layout previews. The
  authoring machine has no LibreOffice, so these are honestly-labeled layout
  drawings from `build_model.json`, NOT a renderer export. On the platform
  (office-renderer preinstalled) the skill produces a real export.
- `page_plan.json` — the page-level plan (claims, bullets, evidence, notes).
- `evidence_map.json` — per-slide traceability to figures/tables/sections/pages.
- `result.json` — structured result with output_contract coverage (semantic
  fields filled), sources, uncertainty, changes.
- `validation_report.json` — all 9 checks pass (0 hard failures, 0 review).
- `build_log.json`, `render_report.json`, `speaker_notes.md` — audit records.

## Reproduce

```bash
python tests/fetch_paper.py                 # downloads the paper PDF
# then run the six-phase pipeline (see ../README.md) with this paper as input
python tests/test_fallback.py               # zero-dependency OOXML round-trip
python tests/test_template.py               # template mode + master integrity
python tests/test_exceptions.py             # encrypted PDF + CJK font detection
```

The test scripts use absolute paths from the authoring session; adjust the `sk`
(skill) and `tr` (test run) variables to your layout before running.

## Attribution

The paper is © the authors; arXiv:1706.03762. Figures/tables are reproduced here
solely for scholarly verification of the conversion pipeline, per the paper's
attribution grant. No scientific data were fabricated.