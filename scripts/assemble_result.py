#!/usr/bin/env python3
"""Assemble /app/output/result.json + evidence_map.json from work artifacts.

output_contract is read verbatim from the case manifest and every field is
accounted for: artifact-like fields are mapped by name heuristics; semantic
fields the script cannot infer are emitted with "_needs_model": true and a
hint, and MUST be filled by the agent before final submission. Honest status,
sources, uncertainty and change records are always included.
"""
import argparse
import glob
import json
import os
import shutil
import sys
from datetime import datetime, timezone

ARTIFACT_MAP = [
    (("presentation", "pptx", "deck", "slides_file", "editable"), "presentation.pptx"),
    (("preview_pdf", "pdf_preview", "rendered_pdf", "export_pdf"), "preview.pdf"),
    (("preview", "png", "render", "thumbnail"), "previews"),
    (("evidence", "provenance", "mapping", "source_map"), "evidence_map.json"),
    (("outline", "plan", "structure", "page_plan"), "page_plan.json"),
    (("validation", "checks", "qa_report"), "validation_report.json"),
    (("render_report", "render_log"), "render_report.json"),
    (("build_log", "changelog", "changes", "decisions"), "build_log.json"),
    (("notes", "script", "speaker"), "speaker_notes.md"),
    (("report", "summary_md", "readme"), "REPORT.md"),
]
SEMANTIC_HINTS = {
    "summary": "One-paragraph summary of the paper's storyline as presented (model-written).",
    "abstract": "Paper abstract or faithful summary (quote source if verbatim).",
    "claims": "List of per-slide claims from page_plan.json.",
    "title": "Deck title from page_plan.json deck.title.",
    "methods": "Methods description faithful to the paper (model-written, cite sections).",
    "results": "Key results with numbers/units exactly as in the paper (model-written).",
    "limitations": "Limitations stated by the paper plus conversion limitations.",
}


def load_json(p, default=None):
    if p and os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def contract_fields(contract):
    """Normalize output_contract into a list of field names (structure unknown)."""
    if contract is None:
        return []
    if isinstance(contract, dict):
        if "fields" in contract and isinstance(contract["fields"], (list, dict)):
            return contract_fields(contract["fields"])
        return list(contract.keys())
    if isinstance(contract, list):
        names = []
        for it in contract:
            if isinstance(it, str):
                names.append(it)
            elif isinstance(it, dict):
                names.append(it.get("name") or it.get("field") or it.get("path") or json.dumps(it)[:40])
        return names
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--status", default="partial", choices=["success", "partial", "failed"])
    args = ap.parse_args()
    manifest = load_json(args.manifest, {})
    work, out = args.work, args.output
    os.makedirs(out, exist_ok=True)
    plan = load_json(os.path.join(work, "page_plan.json"), {})
    build_log = load_json(os.path.join(work, "build_log.json"), {})
    validation = load_json(os.path.join(work, "validation_report.json"), {})
    render = load_json(os.path.join(out, "render_report.json"), {})
    env = load_json(os.path.join(work, "env_report.json"), {})

    # evidence map from plan
    inv = {}
    for p in glob.glob(os.path.join(work, "source", "*", "figures.json")):
        for e in load_json(p, []):
            inv[e["id"]] = e
    emap = []
    for s in plan.get("slides", []):
        figs = []
        for fid in s.get("figures", []):
            e = inv.get(fid, {})
            figs.append({"id": fid, "kind": e.get("kind"), "number": e.get("number"),
                         "page": e.get("page"), "caption": e.get("caption"),
                         "confidence": e.get("confidence"), "resolved": fid in inv})
        emap.append({"slide_id": s.get("id"), "role": s.get("role"), "claim": s.get("claim"),
                     "figures": figs, "evidence": s.get("evidence", []),
                     "source_quotes": [e.get("quote") for e in s.get("evidence", []) if e.get("quote")]})
    with open(os.path.join(out, "evidence_map.json"), "w", encoding="utf-8") as f:
        json.dump({"case_id": manifest.get("case_id"), "slides": emap}, f, ensure_ascii=False, indent=2)
    if plan:
        shutil.copyfile(os.path.join(work, "page_plan.json"), os.path.join(out, "page_plan.json"))
    for name in ("validation_report.json",):
        src = os.path.join(work, name)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(out, name))
    if build_log:
        with open(os.path.join(out, "build_log.json"), "w", encoding="utf-8") as f:
            json.dump(build_log, f, ensure_ascii=False, indent=2)
    # speaker notes export (readable)
    if plan.get("slides"):
        with open(os.path.join(out, "speaker_notes.md"), "w", encoding="utf-8") as f:
            f.write(f"# Speaker notes — {plan.get('deck', {}).get('title', '')}\n\n")
            for i, s in enumerate(plan["slides"], 1):
                f.write(f"## Slide {i} ({s.get('id')}, {s.get('role')}) — {s.get('claim', '')}\n\n")
                f.write((s.get("notes") or "(none)") + "\n\n")

    artifacts = {}
    for name in ("presentation.pptx", "preview.pdf", "evidence_map.json", "page_plan.json",
                 "validation_report.json", "render_report.json", "build_log.json", "speaker_notes.md"):
        if os.path.exists(os.path.join(out, name)):
            artifacts[name] = name
    previews = sorted(glob.glob(os.path.join(out, "previews", "*.png")))
    if previews:
        artifacts["previews"] = [os.path.relpath(p, out).replace("\\", "/") for p in previews]

    uncertainty, changes = [], []
    for w in build_log.get("warnings", []):
        uncertainty.append({"kind": "build-warning", "detail": w})
    for d in build_log.get("decisions", []):
        changes.append({"kind": "build-decision", **d})
    for c in validation.get("checks", []):
        if c["status"] == "fail":
            uncertainty.append({"kind": "validation-failure", "check": c["name"], "detail": c["details"]})
        elif c["status"] == "review":
            uncertainty.append({"kind": "validation-review", "check": c["name"], "detail": c["details"]})
    for w in render.get("warnings", []):
        uncertainty.append({"kind": "render", "detail": w})
    for s in plan.get("slides", []):
        for e in s.get("evidence", []):
            if e.get("confidence") in ("low", "assumed"):
                uncertainty.append({"kind": "evidence-confidence", "slide": s.get("id"), "detail": e})

    status = args.status
    if status == "success":
        if not os.path.exists(os.path.join(out, "presentation.pptx")) or validation.get("hard_failures"):
            status = "partial"
            uncertainty.append({"kind": "status-downgrade",
                                "detail": "presentation missing or hard validation failures remain"})

    result = {
        "case_id": manifest.get("case_id"),
        "status": status,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "artifacts": artifacts,
        "sources": {
            "materials": manifest.get("materials", []),
            "template": manifest.get("template"),
            "starting_deck": manifest.get("starting_deck"),
            "tools": {"python": env.get("python"), "modules": env.get("modules"),
                      "binaries": env.get("binaries"), "renderer": render.get("renderer"),
                      "render_method": render.get("method")},
        },
        "constraints": manifest.get("constraints", {}),
        "uncertainty": uncertainty,
        "changes": changes,
        "limitations": [],
        "slide_count": len(plan.get("slides", [])),
        "storyline": [ {"slide": s.get("id"), "role": s.get("role"), "claim": s.get("claim")}
                       for s in plan.get("slides", []) ],
    }

    # ---- output_contract coverage ----
    contract = manifest.get("output_contract")
    fields = contract_fields(contract)
    coverage, needs_model = {}, []
    for fname in fields:
        fl = str(fname).lower()
        mapped = None
        for keys, target in ARTIFACT_MAP:
            if any(k in fl for k in keys):
                if target == "previews":
                    mapped = artifacts.get("previews")
                elif target in artifacts:
                    mapped = artifacts[target]
                break
        if mapped is not None:
            coverage[fname] = mapped
        else:
            hint = next((h for k, h in SEMANTIC_HINTS.items() if k in fl),
                        "Semantic field: fill faithfully from the paper/plan; cite source locations.")
            coverage[fname] = {"_needs_model": True, "hint": hint}
            needs_model.append(fname)
    result["output_contract"] = contract
    result["output_contract_coverage"] = coverage
    result["needs_model_fields"] = needs_model
    if contract is None:
        result["limitations"].append("case.json exposed no output_contract; result.json uses the skill's "
                                     "standard schema. Agent must inspect case_raw/task text for extra requirements.")

    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": status, "artifacts": list(artifacts),
                      "contract_fields": len(fields), "needs_model_fields": needs_model,
                      "uncertainty_items": len(uncertainty), "result": os.path.join(out, "result.json")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()