# Minimal invocation walkthrough (synthetic example)

This walks the interface end-to-end on the **synthetic** `mini_case`. It is an
illustration, not a formal case result. A real run replaces `paper_excerpt.md`
with the organizer's PDF and reads constraints from `/input/case.json`.

## 1. Inputs

- `mini_case/case.json` — case_id, constraints (audience/time/max_slides/language), `output_contract`.
- `mini_case/paper_excerpt.md` — synthetic paper text (a real run provides a PDF).
- `mini_case/page_plan.example.json` — illustrative page plan the model would write.

## 2. Commands

```bash
SKILL=/skills/weekly-skill            # this skill's directory
WORK=/app/work ; OUT=/app/output ; IN=/input

python3 $SKILL/scripts/check_env.py --work $WORK
python3 $SKILL/scripts/prepare_case.py --input $IN --work $WORK
python3 $SKILL/scripts/extract_pdf.py --pdf $IN/paper.pdf --work $WORK   # real run
# model writes $WORK/page_plan.json (see page_plan.example.json for the shape)
python3 $SKILL/scripts/assemble_result.py --manifest $WORK/case_manifest.json --work $WORK --output $OUT --status partial
python3 $SKILL/scripts/build_deck.py --plan $WORK/page_plan.json --manifest $WORK/case_manifest.json --out $OUT/presentation.pptx
python3 $SKILL/scripts/validate_deck.py --pptx $OUT/presentation.pptx --plan $WORK/page_plan.json --work $WORK --manifest $WORK/case_manifest.json
python3 $SKILL/scripts/render_preview.py --pptx $OUT/presentation.pptx --out $OUT
python3 $SKILL/scripts/assemble_result.py --manifest $WORK/case_manifest.json --work $WORK --output $OUT --status success
# then fill result.json fields listed in needs_model_fields
```

For a quick local smoke test without a PDF, copy `page_plan.example.json` to
`$WORK/page_plan.json`, build a manifest pointing at `mini_case`, and run
`build_deck.py` + `validate_deck.py`. Figure ids `fig1`/`tab1` will be flagged as
unresolved unless an inventory is present — that is the intended safety behavior
(the skill refuses to cite figures it cannot locate).

## 3. Illustrative outputs (examples, not real results)

`result.example.json` shows the shape of `result.json`: artifacts, sources,
uncertainty, changes, and `output_contract_coverage` with `needs_model_fields`.
`presentation.pptx`, `preview.pdf`, `previews/*.png`, `evidence_map.json` are the
real artifacts a run produces.

## 4. Self-check

- `validate_deck.py` exit 0 = no hard failures; review items must be resolved or justified.
- `result.json.needs_model_fields` empty = all semantic contract fields filled.
- `evidence_map.json` has no `resolved:false` = every cited figure exists.