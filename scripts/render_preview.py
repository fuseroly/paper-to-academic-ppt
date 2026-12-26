#!/usr/bin/env python3
"""Render the built PPTX to PDF + per-slide PNG previews.

Preferred: LibreOffice headless (office-renderer) -> real export, then
PyMuPDF/pdftoppm rasterize. Fallback (no renderer): schematic layout previews
drawn from build_model.json with PIL, EVERY page visibly labeled as schematic,
and render_report.json records method="schematic" with the reason. A schematic
PDF is also emitted (multi-page PNG->PDF) so downstream checks have a file, but
it is never presented as a renderer export.
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys


def find_soffice():
    for n in ("soffice", "libreoffice"):
        p = shutil.which(n)
        if p:
            return p
    for p in ("/usr/bin/soffice", "/usr/local/bin/soffice", "/opt/libreoffice/program/soffice",
              "/opt/libreoffice7.6/program/soffice",
              r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
              "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        if os.path.exists(p):
            return p
    hits = glob.glob("/opt/libreoffice*/program/soffice")
    return hits[0] if hits else None


def rasterize(pdf, outdir, dpi=110):
    os.makedirs(outdir, exist_ok=True)
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        doc = fitz.open(pdf)
        for i in range(len(doc)):
            doc[i].get_pixmap(dpi=dpi).save(os.path.join(outdir, f"slide-{i+1:02d}.png"))
        return len(doc), "pymupdf"
    except ImportError:
        pass
    pp = shutil.which("pdftoppm")
    if pp:
        subprocess.run([pp, "-png", "-r", str(dpi), pdf, os.path.join(outdir, "slide")],
                       capture_output=True, timeout=300)
        return len(glob.glob(os.path.join(outdir, "slide*.png"))), "pdftoppm"
    raise RuntimeError("no PDF rasterizer (pymupdf/pdftoppm) available")


def schematic(model_path, outdir, pdf_path):
    from PIL import Image, ImageDraw, ImageFont
    model = json.load(open(model_path, encoding="utf-8"))
    sw, sh = model.get("slide_size_in", [13.333, 7.5])
    scale = 120  # px per inch
    W, H = int(sw * scale), int(sh * scale)
    try:
        font_path = None
        try:
            import matplotlib
            font_path = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf", "DejaVuSans.ttf")
        except Exception:
            pass
        def F(pt):
            px = max(8, int(pt * scale / 72))
            return ImageFont.truetype(font_path, px) if font_path and os.path.exists(font_path) else ImageFont.load_default()
    except Exception:
        def F(pt):
            return ImageFont.load_default()
    os.makedirs(outdir, exist_ok=True)
    pages = []
    for i, s in enumerate(model.get("slides", [])):
        img = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(img)
        for shp in s.get("shapes", []):
            x, y = shp["x"] * scale, shp["y"] * scale
            w, h = shp["w"] * scale, shp["h"] * scale
            if shp["kind"] == "image" and shp.get("image_path") and os.path.exists(shp["image_path"]):
                try:
                    im = Image.open(shp["image_path"]).convert("RGB")
                    im.thumbnail((max(1, int(w)), max(1, int(h))))
                    img.paste(im, (int(x), int(y)))
                except Exception:
                    d.rectangle([x, y, x + w, y + h], outline="#999999")
            elif shp["kind"] == "text":
                color = "#" + shp.get("color", "1F2937")
                f = F(shp.get("size_pt", 18))
                ty = y
                for ln in shp.get("text", "").split("\n"):
                    d.text((x, ty), ln, fill=color, font=f)
                    ty += shp.get("size_pt", 18) * scale / 72 * 1.18
        d.rectangle([0, H - 26, W, H], fill="#FFF3CD")
        d.text((8, H - 22), f"SCHEMATIC LAYOUT PREVIEW (no office renderer) - NOT a PowerPoint export - slide {i+1}",
               fill="#7A5C00", font=F(10))
        fn = os.path.join(outdir, f"slide-{i+1:02d}.png")
        img.save(fn)
        pages.append(img)
    if pages and pdf_path:
        pages[0].save(pdf_path, save_all=True, append_images=pages[1:], resolution=120)
    return len(pages)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--out", required=True, help="output dir (e.g. /app/output)")
    ap.add_argument("--model", default=None, help="build_model.json for schematic fallback")
    ap.add_argument("--dpi", type=int, default=110)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    prev_dir = os.path.join(args.out, "previews")
    report = {"pptx": args.pptx, "method": None, "renderer": None, "pages": 0, "warnings": []}
    soffice = find_soffice()
    pdf_path = os.path.join(args.out, "preview.pdf")
    if soffice:
        try:
            r = subprocess.run([soffice, "--headless", "--norestore", "--convert-to", "pdf",
                                "--outdir", args.out, args.pptx],
                               capture_output=True, text=True, timeout=240)
            produced = os.path.join(args.out, os.path.splitext(os.path.basename(args.pptx))[0] + ".pdf")
            if os.path.exists(produced):
                if produced != pdf_path:
                    os.replace(produced, pdf_path)
                n, how = rasterize(pdf_path, prev_dir, args.dpi)
                report.update(method="libreoffice-export", renderer=soffice, rasterizer=how, pages=n)
            else:
                report["warnings"].append(f"soffice produced no PDF: {r.stderr[:300]}")
        except Exception as e:
            report["warnings"].append(f"soffice failed: {str(e)[:200]}")
    if report["method"] is None:
        model = args.model
        if not model:
            for cand in glob.glob(os.path.join(os.path.dirname(args.out.rstrip("/\\")), "work", "build_model.json")) + \
                      ["/app/work/build_model.json"]:
                if os.path.exists(cand):
                    model = cand
                    break
        if model and os.path.exists(model):
            n = schematic(model, prev_dir, pdf_path)
            report.update(method="schematic", renderer=None, pages=n)
            report["warnings"].append("No office renderer available; previews are SCHEMATIC layout drawings "
                                      "from build_model.json, clearly labeled on every page. Not a renderer export.")
        else:
            report["warnings"].append("No renderer and no build_model.json; no previews produced.")
    with open(os.path.join(args.out, "render_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["pages"] == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()