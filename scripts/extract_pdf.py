#!/usr/bin/env python3
"""Extract text, structure and a figure/table inventory from a paper PDF.

Outputs under <work>/source/<tag>/:
  text.txt        full text with === PAGE n === markers
  structure.json  detected section headings
  figures.json    inventory: id, kind, number, caption, page, bbox, image_path,
                  confidence, method  (ids are stable handles for page plans)
  tables.json     table text/rows where recoverable
  figs/*.png      cropped figure/table images (when locatable)
  pages/*.png     page renders for caption pages (visual fallback)

Backends: PyMuPDF (fitz) preferred; pdftotext/pdftoppm fallback (text-only
inventory, honest low confidence). Encrypted PDFs fail with a clear message.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None

CAP_RE = re.compile(
    r"^\s*(Fig(?:ure)?\.?|Table|Tab\.)\s*(S?\d+[A-Za-z]?|[IVXLC]+)\s*([:.\u2014|]?)\s*(.*)",
    re.S,
)
# Sentence-initial in-text references ("Table 2 summarizes ...") are NOT captions.
REF_VERBS = {
    "summarizes", "summarises", "summarize", "shows", "show", "compares", "compare",
    "gives", "give", "presents", "present", "reports", "report", "lists", "list",
    "illustrates", "illustrate", "displays", "display", "contains", "contain",
    "describes", "describe", "provides", "provide", "demonstrates", "demonstrate",
    "indicates", "indicate", "suggests", "suggest", "is", "are", "was", "were",
    "summarised", "shown", "given", "presented", "reported", "listed",
}


def is_caption(kind_word, number, sep, rest):
    """Distinguish a real caption from a sentence-initial in-text reference."""
    if sep:  # "Figure 1:" / "Table 2." -> strong caption signal
        return True
    first = rest.strip().split(" ")[0].lower().rstrip(",;:") if rest.strip() else ""
    if first in REF_VERBS:
        return False
    # "Fig. 1 caption" style (abbreviated, no separator) is usually a caption;
    # a full-word "Figure/Table N <verb>" without separator is suspect.
    return True
HEAD_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+[A-Z\u4e00-\u9fff]|Abstract|Introduction|Related Work|Method(?:s|ology)?|"
    r"Results?(?:\s+and\s+Discussion)?|Discussion|Conclusions?|Summary|References|Acknowledg|Appendix|"
    r"摘要|引言|方法|结果|讨论|结论|参考文献)",
)


def block_text(block):
    return "\n".join(
        "".join(span["text"] for span in line["spans"])
        for line in block.get("lines", [])
    )


def extract_with_fitz(pdf, outdir, dpi):
    doc = fitz.open(pdf)
    if doc.is_encrypted and not doc.authenticate(""):
        raise SystemExit("ERROR: PDF is encrypted and no empty password works. "
                         "See references/exceptions.md (ask for a decrypted copy; do not guess content).")
    os.makedirs(os.path.join(outdir, "figs"), exist_ok=True)
    os.makedirs(os.path.join(outdir, "pages"), exist_ok=True)

    pages_text, captions, headings = [], [], []
    sizes = []
    for pno in range(len(doc)):
        page = doc[pno]
        txt = page.get_text("text")
        pages_text.append(f"=== PAGE {pno + 1} ===\n{txt}")
        d = page.get_text("dict")
        for b in d["blocks"]:
            if b["type"] != 0:
                continue
            t = block_text(b).strip()
            for line in b["lines"]:
                for s in line["spans"]:
                    if s["text"].strip():
                        sizes.append(s["size"])
            m = CAP_RE.match(t)
            if m and len(t) > 12 and is_caption(m.group(1), m.group(2), m.group(3), m.group(4)):
                kind = "table" if m.group(1).lower().startswith(("table", "tab")) else "figure"
                captions.append({
                    "kind": kind, "number": m.group(2), "caption": re.sub(r"\s+", " ", t),
                    "page": pno + 1, "bbox": list(b["bbox"]), "_block": t,
                })
            first = t.split("\n")[0].strip()
            if HEAD_RE.match(first) and len(first) < 90:
                headings.append({"title": first, "page": pno + 1})

    med = sorted(sizes)[len(sizes) // 2] if sizes else 10.0
    # refine headings with font size evidence
    headings2 = []
    for pno in range(len(doc)):
        for b in doc[pno].get_text("dict")["blocks"]:
            if b["type"] != 0:
                continue
            t = block_text(b).strip()
            first = t.split("\n")[0].strip()
            if not (HEAD_RE.match(first) and len(first) < 90):
                continue
            big = any(s["size"] >= med * 1.12 for line in b["lines"] for s in line["spans"] if s["text"].strip())
            numbered = bool(re.match(r"^\d", first))
            if big or numbered or first.lower() in ("abstract", "references", "摘要", "参考文献"):
                headings2.append({"title": first, "page": pno + 1})
    headings = headings2 or headings

    inventory, tables = [], []
    seen = {}
    for cap in captions:
        key = (cap["kind"], cap["number"])
        if key in seen:  # keep the longer caption occurrence
            if len(cap["caption"]) <= len(seen[key]["caption"]):
                continue
            inventory.remove(seen[key])
        page = doc[cap["page"] - 1]
        cb = cap["bbox"]
        entry = {
            "id": f"{'tab' if cap['kind'] == 'table' else 'fig'}{cap['number']}",
            "kind": cap["kind"], "number": cap["number"],
            "caption": cap["caption"], "page": cap["page"], "bbox": cb,
            "image_path": None, "confidence": "low", "method": "caption-only",
        }
        try:
            if cap["kind"] == "figure":
                crop, conf, method = locate_figure_region(page, cb)
            else:
                crop, conf, method = locate_table_region(page, cb)
            if crop:
                crop = fitz.Rect(crop) & page.rect
                if crop.width > 20 and crop.height > 20:
                    pix = page.get_pixmap(dpi=dpi, clip=crop)
                    fn = os.path.join(outdir, "figs", entry["id"] + ".png")
                    pix.save(fn)
                    entry.update(image_path=fn, confidence=conf, method=method,
                                 crop_bbox=[round(v, 1) for v in crop])
            if cap["kind"] == "table":
                rows = extract_table_rows(page, crop) if crop else None
                tables.append({**{k: entry[k] for k in ("id", "number", "caption", "page")},
                               "rows": rows,
                               "text": page.get_text("text", clip=fitz.Rect(crop)) if crop else None})
        except Exception as e:
            entry["error"] = str(e)[:150]
        seen[key] = entry
        inventory.append(entry)

    # page renders for caption pages (visual fallback / inspection)
    cap_pages = sorted({c["page"] for c in captions})
    for pno in cap_pages[:40]:
        fn = os.path.join(outdir, "pages", f"page-{pno:03d}.png")
        if not os.path.exists(fn):
            doc[pno - 1].get_pixmap(dpi=110).save(fn)

    with open(os.path.join(outdir, "text.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(pages_text))
    with open(os.path.join(outdir, "structure.json"), "w", encoding="utf-8") as f:
        json.dump({"pages": len(doc), "headings": headings,
                   "body_font_size_median": round(med, 2)}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(outdir, "figures.json"), "w", encoding="utf-8") as f:
        json.dump(inventory, f, ensure_ascii=False, indent=2)
    with open(os.path.join(outdir, "tables.json"), "w", encoding="utf-8") as f:
        json.dump(tables, f, ensure_ascii=False, indent=2)
    return {"backend": "pymupdf", "pages": len(doc), "figures": sum(1 for i in inventory if i["kind"] == "figure"),
            "tables": sum(1 for i in inventory if i["kind"] == "table")}


def locate_figure_region(page, cb):
    """Figure captions sit BELOW the figure. Find image/drawing region above."""
    d = page.get_text("dict")
    x0, y0, x1, y1 = cb
    imgs = [b["bbox"] for b in d["blocks"] if b["type"] == 1
            and b["bbox"][3] <= y0 + 3 and b["bbox"][2] > x0 - 10 and b["bbox"][0] < x1 + 10
            and b["bbox"][1] > y0 - 500]
    if imgs:
        rx0 = min(min(b[0] for b in imgs), x0)
        ry0 = min(b[1] for b in imgs)
        rx1 = max(max(b[2] for b in imgs), x1)
        return (rx0 - 3, ry0 - 3, rx1 + 3, y0 - 2), "high", "embedded-image"
    drawings = [dr["rect"] for dr in page.get_drawings()
                if dr["rect"].y1 <= y0 + 3 and dr["rect"].y0 > y0 - 500
                and dr["rect"].x1 > x0 - 10 and dr["rect"].x0 < x1 + 10
                and dr["rect"].width > 8 and dr["rect"].height > 8]
    text_above = [b["bbox"] for b in d["blocks"] if b["type"] == 0
                  and b["bbox"][3] < y0 - 5
                  and b["bbox"][2] > x0 and b["bbox"][0] < x1
                  and len(block_text(b)) > 120]
    top_bound = max((b[3] for b in text_above), default=page.rect.y0 + 30)
    if drawings:
        near = [r for r in drawings if r.y0 >= top_bound - 5]
        if near:
            rx0 = min(min(r.x0 for r in near), x0)
            rx1 = max(max(r.x1 for r in near), x1)
            ry0 = min(r.y0 for r in near)
            return (rx0 - 3, ry0 - 3, rx1 + 3, y0 - 2), "medium", "vector-drawings"
    if y0 - top_bound > 60:
        return (x0 - 3, top_bound + 2, x1 + 3, y0 - 2), "low", "text-gap-guess"
    return None, "low", "not-located"


def looks_tabular(block):
    """Detect tabular structure two ways: (a) lines start at several distinct
    column x-positions (cells rendered as separate lines), or (b) lines contain
    a few column fragments separated by large horizontal gaps. A prose paragraph
    has lines all starting at one left margin with contiguous spans."""
    lines = [l for l in block.get("lines", [])
             if "".join(s["text"] for s in l["spans"]).strip()]
    if len(lines) < 3:
        return False
    width = block["bbox"][2] - block["bbox"][0]
    # (a) distinct column-start clusters across lines
    xs = sorted(l["bbox"][0] for l in lines)
    clusters = []
    for x in xs:
        if not clusters or x - clusters[-1] > 12:
            clusters.append(x)
    if len(clusters) >= 3 and width > 150:
        return True
    # (b) within-line column gaps
    tabular = 0
    for line in lines:
        spans = [s for s in line["spans"] if s["text"].strip()]
        if 2 <= len(spans) <= 10:
            if any(b["bbox"][0] - a["bbox"][2] > 18 for a, b in zip(spans, spans[1:])):
                tabular += 1
    return tabular >= max(1, int(len(lines) * 0.4))


def locate_table_region(page, cb):
    """Table captions usually sit ABOVE the table. Extend down through table-row
    blocks until a prose paragraph, heading, or large vertical gap is reached."""
    x0, y0, x1, y1 = cb
    d = page.get_text("dict")
    below = [b for b in d["blocks"] if b["type"] == 0
             and b["bbox"][1] >= y1 - 2 and b["bbox"][1] < y1 + 500
             and b["bbox"][2] > x0 - 10 and b["bbox"][0] < x1 + 10]
    below.sort(key=lambda b: b["bbox"][1])
    bottom, prev_y1 = y1, y1
    for b in below:
        t = block_text(b).strip()
        bx0, by0, bx1, by1 = b["bbox"]
        first = t.split("\n")[0]
        if HEAD_RE.match(first):
            break
        if by0 - prev_y1 > 25:
            break
        if len(t) > 150 and not looks_tabular(b):
            break
        bottom = max(bottom, by1)
        prev_y1 = by1
    if bottom <= y1 + 5:
        return None, "low", "not-located"
    return (x0 - 3, y1 + 1, x1 + 3, bottom + 3), "medium", "text-region-below-caption"


def extract_table_rows(page, crop):
    for strat in ("lines", "text"):
        try:
            tabs = page.find_tables(clip=fitz.Rect(crop), strategy=strat)
            if tabs.tables:
                rows = tabs.tables[0].extract()
                if rows and any(any(c for c in r) for r in rows):
                    return rows
        except Exception:
            pass
    return None


def extract_with_poppler(pdf, outdir, dpi):
    pdftotext = shutil.which("pdftotext")
    if not pdftotext:
        raise SystemExit("ERROR: neither PyMuPDF nor pdftotext available; cannot parse PDF. "
                         "Install pymupdf via pip or provide pdftotext.")
    txt = subprocess.run([pdftotext, "-layout", pdf, "-"], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=180).stdout
    pages = txt.split("\f")
    os.makedirs(os.path.join(outdir, "pages"), exist_ok=True)
    parts, inventory, headings = [], [], []
    pdftoppm = shutil.which("pdftoppm")
    for i, ptxt in enumerate(pages):
        if not ptxt.strip():
            continue
        pno = i + 1
        parts.append(f"=== PAGE {pno} ===\n{ptxt}")
        for m in CAP_RE.finditer(ptxt):
            line = m.group(0).split("\n")[0]
            if len(line) < 12 or not is_caption(m.group(1), m.group(2), m.group(3), m.group(4)):
                continue
            kind = "table" if m.group(1).lower().startswith(("table", "tab")) else "figure"
            num = m.group(2)
            eid = f"{'tab' if kind == 'table' else 'fig'}{num}"
            if any(e["id"] == eid for e in inventory):
                continue
            img = None
            if pdftoppm:
                fn = os.path.join(outdir, "pages", f"page-{pno:03d}.png")
                if not os.path.exists(fn):
                    subprocess.run([pdftoppm, "-png", "-r", "110", "-f", str(pno), "-l", str(pno),
                                    pdf, os.path.join(outdir, "pages", "page")],
                                   capture_output=True, timeout=120)
                    gen = os.path.join(outdir, "pages", f"page-{pno:03d}.png")
                    alt = os.path.join(outdir, "pages", f"page-{pno}.png")
                    if os.path.exists(alt) and not os.path.exists(gen):
                        os.replace(alt, gen)
                img = fn if os.path.exists(fn) else None
            inventory.append({"id": eid, "kind": kind, "number": num,
                              "caption": re.sub(r"\s+", " ", line), "page": pno, "bbox": None,
                              "image_path": img, "confidence": "low",
                              "method": "text-only+page-render" if img else "text-only"})
        for line in ptxt.split("\n"):
            s = line.strip()
            if HEAD_RE.match(s) and len(s) < 90:
                headings.append({"title": s, "page": pno})
    with open(os.path.join(outdir, "text.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    with open(os.path.join(outdir, "structure.json"), "w", encoding="utf-8") as f:
        json.dump({"pages": len(pages), "headings": headings}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(outdir, "figures.json"), "w", encoding="utf-8") as f:
        json.dump(inventory, f, ensure_ascii=False, indent=2)
    with open(os.path.join(outdir, "tables.json"), "w", encoding="utf-8") as f:
        json.dump([], f, ensure_ascii=False, indent=2)
    return {"backend": "poppler", "pages": len(pages),
            "figures": sum(1 for i in inventory if i["kind"] == "figure"),
            "tables": sum(1 for i in inventory if i["kind"] == "table")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--tag", default=None)
    ap.add_argument("--dpi", type=int, default=170)
    args = ap.parse_args()
    tag = args.tag or os.path.splitext(os.path.basename(args.pdf))[0]
    tag = re.sub(r"[^\w.-]", "_", tag)[:60]
    outdir = os.path.join(args.work, "source", tag)
    os.makedirs(outdir, exist_ok=True)
    if fitz is not None:
        summary = extract_with_fitz(args.pdf, outdir, args.dpi)
    else:
        summary = extract_with_poppler(args.pdf, outdir, args.dpi)
    summary.update(pdf=args.pdf, tag=tag, outdir=outdir)
    with open(os.path.join(outdir, "extract_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()