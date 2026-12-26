#!/usr/bin/env python3
"""Validate the built deck against plan, source inventory and case constraints.

Checks (hard failures exit 1; review items must be resolved or justified):
  slide-budget, storyline-coverage, figure-refs, text-overflow,
  notes-presence, notes-duplication (review), numeric-provenance (review),
  template-integrity, fonts-used.
Writes <work>/validation_report.json (copied to output by assemble_result.py).
"""
import argparse
import glob
import hashlib
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import textfit

ROLE_SYNONYMS = {
    "title": {"title"},
    "problem": {"problem", "motivation", "background", "question", "intro", "introduction"},
    "method": {"method", "methods", "methodology", "approach", "model", "setup"},
    "evidence": {"evidence", "result", "results", "finding", "findings", "experiment", "validation", "analysis"},
    "conclusion": {"conclusion", "conclusions", "takeaway", "summary", "discussion"},
    "limits": {"limits", "limitation", "limitations", "caveat", "caveats", "threats"},
}
STOP = set("the a an and or of to in for with on by is are was were be this that these those it its as at from we our you your they their he she not no but can may will show shows shown using used use".split()) | \
       set("的 了 和 与 在 是 对 为 我们 本文 该 此 及 或 等 中 上 下 个 种 方法 结果 表明 显示 通过 基于".split())


def load_json(p, default=None):
    if p and os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def tokens(text):
    words = re.findall(r"[A-Za-z][A-Za-z\-]+|\d+(?:\.\d+)?|[\u4e00-\u9fff]", text.lower())
    return {w for w in words if w not in STOP and len(w) > 1 or re.match(r"[\u4e00-\u9fff]", w)}


def slide_texts_pptx(path):
    from pptx import Presentation
    prs = Presentation(path)
    out = []
    for slide in prs.slides:
        texts, notes = [], ""
        for shp in slide.shapes:
            if shp.has_text_frame:
                texts.append(shp.text_frame.text)
            if shp.has_table:
                for row in shp.table.rows:
                    texts.append(" ".join(c.text for c in row.cells))
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text
        out.append({"text": "\n".join(texts), "notes": notes})
    return out


def slide_texts_xml(path):
    out = []
    with zipfile.ZipFile(path) as z:
        slides = sorted([n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)],
                        key=lambda n: int(re.search(r"(\d+)", n).group(1)))
        for sn in slides:
            xml = z.read(sn).decode("utf-8", "replace")
            texts = re.findall(r"<a:t>([^<]*)</a:t>", xml)
            n = int(re.search(r"(\d+)", sn).group(1))
            notes = ""
            nn = f"ppt/notesSlides/notesSlide{n}.xml"
            if nn in z.namelist():
                notes = " ".join(re.findall(r"<a:t>([^<]*)</a:t>", z.read(nn).decode("utf-8", "replace")))
            out.append({"text": "\n".join(texts), "notes": notes})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--manifest", required=True)
    args = ap.parse_args()
    plan = load_json(args.plan, {})
    manifest = load_json(args.manifest, {})
    model = load_json(os.path.join(args.work, "build_model.json"), {"slides": []})
    checks, reviews = [], []

    def add(name, status, details):
        checks.append({"name": name, "status": status, "details": details})

    # source corpus
    src = []
    for p in glob.glob(os.path.join(args.work, "source", "*", "text.txt")):
        src.append(open(p, encoding="utf-8").read())
    inv = {}
    for p in glob.glob(os.path.join(args.work, "source", "*", "figures.json")):
        for e in load_json(p, []):
            inv[e["id"]] = e
            src.append(e.get("caption", ""))
    for p in glob.glob(os.path.join(args.work, "source", "*", "tables.json")):
        for t in load_json(p, []):
            src.append(t.get("caption", "") + " " + (t.get("text") or ""))
    src_text = "\n".join(src)
    src_norm = re.sub(r"[,\s]", "", src_text)

    slides = plan.get("slides", [])
    # 1 slide budget
    max_slides = manifest.get("constraints", {}).get("max_slides")
    try:
        max_slides = int(max_slides) if max_slides else None
    except Exception:
        max_slides = None
    try:
        stexts = slide_texts_pptx(args.pptx)
        backend = "python-pptx"
    except Exception:
        stexts = slide_texts_xml(args.pptx)
        backend = "xml-fallback"
    if max_slides and len(stexts) > max_slides:
        add("slide-budget", "fail", f"{len(stexts)} slides > max_slides={max_slides}")
    else:
        add("slide-budget", "pass", f"{len(stexts)} slides (limit {max_slides})")

    # 2 storyline coverage
    roles = {s.get("role", "").lower() for s in slides}
    missing = []
    for canon, syns in ROLE_SYNONYMS.items():
        if canon == "title":
            continue
        if not (roles & syns):
            missing.append(canon)
    if missing:
        add("storyline-coverage", "fail", f"missing required storyline roles: {missing}")
    else:
        add("storyline-coverage", "pass", f"roles present: {sorted(roles)}")

    # 3 figure refs
    bad = []
    for s in slides:
        for fid in s.get("figures", []):
            if fid not in inv:
                bad.append({"slide": s.get("id"), "fig": fid})
        if s.get("table", {}).get("id") and s["table"]["id"] not in inv:
            bad.append({"slide": s.get("id"), "table": s["table"]["id"]})
    if bad:
        add("figure-refs", "fail", f"references not in extracted inventory: {bad}")
    else:
        nrefs = sum(len(s.get("figures", [])) for s in slides)
        add("figure-refs", "pass", f"{nrefs} figure refs all resolve; inventory has {len(inv)} items")

    # 4 text overflow (re-estimate with the same metrics as build)
    over = []
    for ms in model.get("slides", []):
        for shp in ms.get("shapes", []):
            if shp["kind"] != "text" or not shp.get("text"):
                continue
            size = shp.get("size_pt", 18)
            _, _, ov = textfit.fit_text(shp["text"], size, shp["w"] * 72, shp["h"] * 72, size)
            if ov:
                over.append({"slide": ms["id"], "label": shp.get("label"), "size_pt": size})
    if over:
        add("text-overflow", "fail", f"{len(over)} boxes overflow: {over[:10]}")
    else:
        add("text-overflow", "pass", "no estimated overflow at recorded sizes")

    # 5/6 notes presence + duplication
    no_notes, dup = [], []
    for i, (s, st) in enumerate(zip(slides, stexts)):
        if s.get("role") == "title":
            continue
        nt = st["notes"].strip()
        if len(nt) < 20:
            no_notes.append(s.get("id"))
            continue
        # content intentionally moved from slide to notes is not "duplication"
        nt_core = re.split(r"\[Content moved here due to slide space limits\]", nt)[0]
        nt_core = re.sub(r"\[bullet moved to notes\][^\n]*", "", nt_core)
        slide_tok = tokens(st["text"])
        notes_tok = tokens(nt_core)
        if slide_tok:
            ratio = len(slide_tok & notes_tok) / len(slide_tok)
            if ratio > 0.65:
                dup.append({"slide": s.get("id"), "overlap": round(ratio, 2)})
    if no_notes:
        add("notes-presence", "fail", f"slides missing substantive notes: {no_notes}")
    else:
        add("notes-presence", "pass", "all content slides have notes")
    if dup:
        add("notes-duplication", "review", f"notes repeat slide text (overlap>0.65): {dup}")
        reviews.extend({"kind": "notes-duplication", **d} for d in dup)
    else:
        add("notes-duplication", "pass", "notes do not duplicate slide text")

    # 7 numeric provenance
    unver = []
    for i, (s, st) in enumerate(zip(slides, stexts)):
        body = st["text"]
        for m in re.finditer(r"\d+(?:[.,]\d+)*\s*%?", body):
            num = m.group(0).strip()
            core = re.sub(r"[,\s%]", "", num)
            if not core:
                continue
            if core in src_norm:
                continue
            ctx = body[max(0, m.start() - 50):m.end() + 50].replace("\n", " ")
            unver.append({"slide": s.get("id"), "number": num, "context": ctx})
    if unver:
        add("numeric-provenance", "review",
            f"{len(unver)} numbers not found verbatim in source; verify or correct each")
        reviews.extend({"kind": "numeric-provenance", **u} for u in unver)
    else:
        add("numeric-provenance", "pass", "all slide numbers found in source text/captions")

    # 8 template integrity
    template = manifest.get("template")
    if template and os.path.exists(template):
        try:
            with zipfile.ZipFile(template) as zt, zipfile.ZipFile(args.pptx) as zo:
                tm = {n: hashlib.sha256(zt.read(n)).hexdigest() for n in zt.namelist()
                      if n.startswith("ppt/slideMasters/") and n.endswith(".xml")}
                om = {n: hashlib.sha256(zo.read(n)).hexdigest() for n in zo.namelist()
                      if n.startswith("ppt/slideMasters/") and n.endswith(".xml")}
                altered = [n for n in tm if n in om and tm[n] != om[n]]
                lost = [n for n in tm if n not in om]
                if altered or lost:
                    add("template-integrity", "fail", f"masters altered={altered} lost={lost}")
                else:
                    add("template-integrity", "pass", f"{len(tm)} master parts byte-identical")
        except Exception as e:
            add("template-integrity", "review", f"could not compare: {e}")
    else:
        add("template-integrity", "pass", "no template provided (default theme)")

    # 9 fonts
    fonts = set()
    with zipfile.ZipFile(args.pptx) as z:
        for n in z.namelist():
            if re.match(r"ppt/slides/slide\d+\.xml$", n):
                fonts.update(re.findall(r'typeface="([^"]+)"', z.read(n).decode("utf-8", "replace")))
    add("fonts-used", "pass", sorted(f for f in fonts if f and not f.startswith("+")))

    hard = [c for c in checks if c["status"] == "fail"]
    report = {"pptx": args.pptx, "backend": backend, "checks": checks,
              "hard_failures": len(hard), "review_items": reviews,
              "verdict": "fail" if hard else ("review" if reviews else "pass")}
    out = os.path.join(args.work, "validation_report.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(1 if hard else 0)


if __name__ == "__main__":
    main()