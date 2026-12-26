#!/usr/bin/env python3
"""Zero-dependency editable PPTX writer (fallback when python-pptx is absent).

Writes a minimal but schema-valid PresentationML package: default academic
theme, explicit text boxes, PNG figures, speaker notes. Template/adapt modes are
NOT supported here; the degradation is recorded in build_log.json. Output is
fully editable in PowerPoint/LibreOffice and round-trips through python-pptx.
"""
import glob
import json
import os
import re
import struct
import sys
import zipfile
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import textfit

NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
EMU_IN = 914400
SW, SH = 13.333, 7.5


def load_json(p, default=None):
    if p and os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def png_size(path):
    try:
        with open(path, "rb") as f:
            head = f.read(24)
        if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
            w, h = struct.unpack(">II", head[16:24])
            return w, h
    except Exception:
        pass
    return None


def E(inches):
    return int(round(inches * EMU_IN))


def text_shape(sid, name, x, y, w, h, lines, size, bold, color, font, align="l"):
    paras = []
    b_attr = ' b="1"' if bold else ''
    for ln in lines:
        rpr = (f'<a:rPr lang="en-US" sz="{int(size * 100)}"{b_attr} dirty="0">'
               f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
               f'<a:latin typeface="{escape(font)}"/><a:ea typeface="{escape(font)}"/></a:rPr>')
        paras.append(f'<a:p><a:pPr algn="{align}"/><a:r>{rpr}<a:t>{escape(ln)}</a:t></a:r></a:p>')
    if not paras:
        paras = ['<a:p><a:endParaRPr lang="en-US"/></a:p>']
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{escape(name)}"/>'
            f'<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{E(x)}" y="{E(y)}"/><a:ext cx="{E(w)}" cy="{E(h)}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0"><a:noAutofit/></a:bodyPr>'
            f'<a:lstStyle/>{"".join(paras)}</p:txBody></p:sp>')


def pic_shape(sid, name, rid, x, y, w, h, desc=""):
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="{sid}" name="{escape(name)}" descr="{escape(desc)}"/>'
            f'<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            f'<p:spPr><a:xfrm><a:off x="{E(x)}" y="{E(y)}"/><a:ext cx="{E(w)}" cy="{E(h)}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')


THEME = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="AcademicDefault"><a:themeElements><a:clrScheme name="Academic"><a:dk1><a:srgbClr val="1F2937"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="0F4C81"/></a:dk2><a:lt2><a:srgbClr val="EEF2F7"/></a:lt2><a:accent1><a:srgbClr val="0F4C81"/></a:accent1><a:accent2><a:srgbClr val="C0392B"/></a:accent2><a:accent3><a:srgbClr val="2E7D32"/></a:accent3><a:accent4><a:srgbClr val="8E44AD"/></a:accent4><a:accent5><a:srgbClr val="D35400"/></a:accent5><a:accent6><a:srgbClr val="16A085"/></a:accent6><a:hlink><a:srgbClr val="0F4C81"/></a:hlink><a:folHlink><a:srgbClr val="6B7280"/></a:folHlink></a:clrScheme><a:fontScheme name="Academic"><a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme><a:fmtScheme name="Office"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst><a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="25400"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="38100"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>'''

MASTER = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster ''' + NS + '''><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>'''

LAYOUT = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout ''' + NS + ''' type="blank" preserve="1"><p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'''

NOTES_MASTER = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:notesMaster ''' + NS + '''><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/></p:notesMaster>'''


def build(plan, manifest, theme, out_path):
    work = manifest.get("work_dir", "/app/work")
    inv = {}
    for p in glob.glob(os.path.join(work, "source", "*", "figures.json")):
        for e in load_json(p, []):
            inv.setdefault(e["id"], e)
    C = theme["colors"]
    font = theme["fonts"]["body"]
    log = {"mode": "default-zero-dependency-fallback", "layout_mapping": [],
           "fonts": {"body": font}, "decisions": [], "warnings": [
               "python-pptx unavailable: built with zero-dependency OOXML writer; "
               "template/adapt modes unsupported in fallback"]}
    model = {"slides": [], "slide_size_in": [SW, SH]}
    meta = plan.get("deck", {})
    slides = plan.get("slides", [])
    max_slides = manifest.get("constraints", {}).get("max_slides")
    try:
        max_slides = int(max_slides) if max_slides else None
    except Exception:
        max_slides = None
    if max_slides and len(slides) > max_slides:
        nonbackup = [s for s in slides if s.get("role") != "backup"]
        if len(nonbackup) > max_slides:
            raise SystemExit(f"ERROR: {len(nonbackup)} non-backup slides exceed max_slides={max_slides}")
        log["decisions"].append({"slide": "deck", "issue": "slide budget", "action": "dropped backup slides"})
        slides = nonbackup[:max_slides]

    parts, slide_xmls, notes_xmls, media = {}, [], [], {}
    rid_counter = 0
    for i, s in enumerate(slides):
        shapes, rels, model_shapes = [], [], []
        rid_counter += 100
        sid = rid_counter
        role = s.get("role", "content")
        headline = s.get("title") or s.get("claim") or ""

        def add_text(x, y, w, h, text, size, bold, color, label, align="l", floor=None):
            nonlocal sid
            floor = floor or (textfit.FONT_FLOOR["title"] if label == "title" else textfit.FONT_FLOOR["body"])
            size2, lines, overflow = textfit.fit_text(text, size, w * 72, h * 72, floor)
            sid += 1
            shapes.append(text_shape(sid, f"{label} {i+1}", x, y, w, h, lines, size2, bold, color, font, align))
            model_shapes.append({"kind": "text", "x": x, "y": y, "w": w, "h": h,
                                 "text": "\n".join(lines), "size_pt": size2, "bold": bold,
                                 "color": color, "label": label})
            if overflow:
                s.setdefault("_overflow_notes", []).append(f"[{label}] {text}")
                log["decisions"].append({"slide": s.get("id"), "issue": f"{label} overflow",
                                         "action": "full text moved to notes"})

        if role == "title":
            add_text(0.9, 2.2, SW - 1.8, 1.6, meta.get("title", headline), 36, True, C["ink"], "title", "ctr")
            if meta.get("subtitle") or s.get("claim"):
                add_text(1.2, 3.9, SW - 2.4, 0.8, meta.get("subtitle") or s.get("claim"), 20, False, C["muted"], "subtitle", "ctr", 12)
            m = " · ".join(x for x in (meta.get("authors"), meta.get("venue"), meta.get("date")) if x)
            if m:
                add_text(1.2, 5.0, SW - 2.4, 0.6, m, 14, False, C["muted"], "meta", "ctr", 9)
        else:
            add_text(0.55, 0.35, SW - 1.1, 1.0, headline, 28, True, C["accent"], "title")
            content = {"x": 0.55, "y": 1.6, "w": SW - 1.1, "h": SH - 2.35}
            figs = []
            for fid in s.get("figures", []):
                if fid not in inv:
                    raise SystemExit(f"ERROR: figure id '{fid}' not in inventory")
                figs.append(inv[fid])
            if figs:
                n = len(figs)
                if n == 1 and s.get("figure_layout", "right") == "right":
                    areas = [{"x": content["x"] + content["w"] * 0.46, "y": content["y"],
                              "w": content["w"] * 0.54, "h": content["h"]}]
                else:
                    areas = [{"x": content["x"] + k * content["w"] / min(n, 2),
                              "y": content["y"] + (content["h"] * 0.38 if s.get("bullets") else 0),
                              "w": content["w"] / min(n, 2) - 0.15,
                              "h": content["h"] * (0.62 if s.get("bullets") else 1.0) - 0.4}
                             for k in range(min(n, 2))]
                for k, fig in enumerate(figs[:2]):
                    a = areas[k]
                    img = fig.get("image_path")
                    if img and os.path.exists(img):
                        sz = png_size(img)
                        if sz:
                            iw, ih = sz
                            scale = min(a["w"] / (iw / 96.0), a["h"] / (ih / 96.0))
                            w, h = iw / 96.0 * scale, ih / 96.0 * scale
                        else:
                            w, h = a["w"], a["h"]
                        mkey = f"media{len(media)+1}.png"
                        media[mkey] = img
                        rid = f"rId{len(rels)+2}"
                        rels.append((rid, f"../media/{mkey}",
                                     "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"))
                        sid += 1
                        shapes.append(pic_shape(sid, fig["id"], rid, a["x"] + (a["w"] - w) / 2, a["y"], w, h,
                                                fig.get("caption", "")[:200]))
                        model_shapes.append({"kind": "image", "x": a["x"] + (a["w"] - w) / 2, "y": a["y"],
                                             "w": w, "h": h, "image_path": img, "label": fig["id"]})
                    else:
                        add_text(a["x"], a["y"], a["w"], 0.6,
                                 f"[{fig['kind'].capitalize()} {fig['number']} (p.{fig['page']}): image not extractable — see paper]",
                                 14, False, C["muted"], "caption", floor=11)
                    add_text(a["x"], a["y"] + a["h"] + 0.05, a["w"], 0.4,
                             f"{fig['kind'].capitalize()} {fig['number']} (p.{fig['page']}) — " + fig.get("caption", "")[:110],
                             11, False, C["muted"], "source", floor=9)
            if s.get("bullets"):
                bw = content["w"] * (0.44 if figs else 1.0)
                add_text(content["x"], content["y"], bw, content["h"],
                         "\n".join("• " + b for b in s["bullets"]), 20, False, C["ink"], "bullets")
        add_text(0.55, SH - 0.42, 8.0, 0.3, (meta.get("footer") or meta.get("title", ""))[:60], 10, False, C["muted"], "footer", floor=9)
        add_text(SW - 1.0, SH - 0.42, 0.5, 0.3, str(i + 1), 10, False, C["muted"], "pageno", "r", 9)

        # notes
        notes = s.get("notes", "")
        if s.get("_overflow_notes"):
            notes += "\n\n[Content moved here due to slide space limits]\n" + "\n".join(s["_overflow_notes"])
        nrid = "rId1"
        rels.append((nrid, f"../notesSlides/notesSlide{i+1}.xml",
                     "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide"))
        nparas = "".join(
            f'<a:p><a:r><a:rPr lang="en-US" sz="1200" dirty="0"/><a:t>{escape(ln)}</a:t></a:r></a:p>'
            for ln in (notes or " ").split("\n"))
        notes_xmls.append('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                          f'<p:notes {NS}><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                          '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
                          f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes Placeholder"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
                          '<p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr/>'
                          f'<p:txBody><a:bodyPr/><a:lstStyle/>{nparas}</p:txBody></p:sp>'
                          '</p:spTree></p:cSld></p:notes>')
        # slide rels: layout first
        srels = [('rId1', '../slideLayouts/slideLayout1.xml',
                  'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout')] + rels
        relxml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + \
                 "".join(f'<Relationship Id="{r}" Type="{t}" Target="{tg}"/>' for r, tg, t in srels) + '</Relationships>'
        slide_xmls.append(('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                           f'<p:sld {NS}><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                           '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
                           + "".join(shapes) + '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>', relxml))
        model["slides"].append({"id": s.get("id"), "role": role, "claim": s.get("claim"), "shapes": model_shapes})

    n = len(slide_xmls)
    # presentation rels: rId1 master, rId2..n+1 slides, rId(n+2) notesMaster, rId(n+3) theme? theme via master only
    pres_rels = [('rId1', 'slideMasters/slideMaster1.xml',
                  'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster')]
    for i in range(n):
        pres_rels.append((f'rId{i+2}', f'slides/slide{i+1}.xml',
                          'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide'))
    pres_rels.append((f'rId{n+2}', 'notesMasters/notesMaster1.xml',
                      'http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesMaster'))
    sldids = "".join(f'<p:sldId id="{256+i}" r:id="rId{i+2}"/>' for i in range(n))
    parts['ppt/presentation.xml'] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                                     f'<p:presentation {NS} saveSubsetFonts="1">'
                                     '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
                                     f'<p:notesMasterIdLst><p:notesMasterId r:id="rId{n+2}"/></p:notesMasterIdLst>'
                                     f'<p:sldIdLst>{sldids}</p:sldIdLst>'
                                     f'<p:sldSz cx="{E(SW)}" cy="{E(SH)}"/><p:notesSz cx="{E(7.5)}" cy="{E(10)}"/>'
                                     '</p:presentation>')
    parts['ppt/_rels/presentation.xml.rels'] = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + \
        "".join(f'<Relationship Id="{r}" Type="{t}" Target="{tg}"/>' for r, tg, t in pres_rels) + '</Relationships>'
    parts['ppt/slideMasters/slideMaster1.xml'] = MASTER
    parts['ppt/slideMasters/_rels/slideMaster1.xml.rels'] = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' \
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>' \
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/></Relationships>'
    parts['ppt/slideLayouts/slideLayout1.xml'] = LAYOUT
    parts['ppt/slideLayouts/_rels/slideLayout1.xml.rels'] = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' \
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>'
    parts['ppt/notesMasters/notesMaster1.xml'] = NOTES_MASTER
    parts['ppt/notesMasters/_rels/notesMaster1.xml.rels'] = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' \
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/></Relationships>'
    parts['ppt/theme/theme1.xml'] = THEME
    for i, (xml, relxml) in enumerate(slide_xmls):
        parts[f'ppt/slides/slide{i+1}.xml'] = xml
        parts[f'ppt/slides/_rels/slide{i+1}.xml.rels'] = relxml
        parts[f'ppt/notesSlides/notesSlide{i+1}.xml'] = notes_xmls[i]
        parts[f'ppt/notesSlides/_rels/notesSlide{i+1}.xml.rels'] = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' \
            f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="../slides/slide{i+1}.xml"/>' \
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesMaster" Target="../notesMasters/notesMaster1.xml"/></Relationships>'
    parts['_rels/.rels'] = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' \
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>' \
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>' \
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/></Relationships>'
    parts['docProps/core.xml'] = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>' + escape(meta.get("title", "Academic Presentation")) + '</dc:title><dc:creator>paper-to-academic-ppt skill</dc:creator></cp:coreProperties>'
    parts['docProps/app.xml'] = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>paper-to-academic-ppt</Application><Slides>' + str(n) + '</Slides></Properties>'
    ct = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
          '<Default Extension="xml" ContentType="application/xml"/>',
          '<Default Extension="png" ContentType="image/png"/>',
          '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
          '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
          '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
          '<Override PartName="/ppt/notesMasters/notesMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml"/>',
          '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
          '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
          '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>']
    for i in range(n):
        ct.append(f'<Override PartName="/ppt/slides/slide{i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>')
        ct.append(f'<Override PartName="/ppt/notesSlides/notesSlide{i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>')
    ct.append('</Types>')
    parts['[Content_Types].xml'] = "".join(ct)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in parts.items():
            z.writestr(name, content)
        for mkey, path in media.items():
            z.write(path, f"ppt/media/{mkey}")
    with open(os.path.join(work, "build_model.json"), "w", encoding="utf-8") as f:
        json.dump(model, f, ensure_ascii=False, indent=2)
    with open(os.path.join(work, "build_log.json"), "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)
    print(json.dumps({"mode": log["mode"], "slides": n, "out": out_path}, ensure_ascii=False))