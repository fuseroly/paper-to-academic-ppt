#!/usr/bin/env python3
"""Build an editable academic PPTX from page_plan.json + case_manifest.json.

Modes:
  adapt    - edit a provided starting deck per plan.slides[].adapt mappings
  template - fill a provided template's layouts/placeholders (master untouched)
  default  - clean academic theme drawn explicitly (no template provided)

Guarantees: font-size floors (no shrink-to-unreadable), overflow moved to notes
with a change record, figure ids resolved against the extracted inventory,
speaker notes written, build_model.json + build_log.json for audit/preview.
Falls back to zero-dependency OOXML writer when python-pptx is unavailable.
"""
import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import textfit

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)


def load_json(p, default=None):
    if p and os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def load_inventory(work):
    inv = {}
    for p in glob.glob(os.path.join(work, "source", "*", "figures.json")):
        tag = os.path.basename(os.path.dirname(p))
        for e in load_json(p, []):
            key = e["id"] if e["id"] not in inv else f"{tag}:{e['id']}"
            e = dict(e)
            e["source_tag"] = tag
            inv[key] = e
    return inv


def has_cjk(s):
    return any(ord(c) >= 0x2E80 for c in s)


def pick_cjk_font():
    try:
        from matplotlib import font_manager
        for name in ("Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC",
                     "WenQuanYi Zen Hei", "SimHei", "Arial Unicode MS"):
            try:
                f = font_manager.findfont(name, fallback_to_default=False)
                if f and os.path.exists(f):
                    return name
            except Exception:
                continue
    except Exception:
        pass
    return None


class DeckBuilder:
    def __init__(self, plan, manifest, theme, out_path):
        self.plan = plan
        self.manifest = manifest
        self.theme = theme
        self.out = out_path
        self.inv = load_inventory(manifest.get("work_dir", "/app/work"))
        self.log = {"mode": None, "layout_mapping": [], "fonts": {}, "decisions": [], "warnings": []}
        self.model = {"slides": [], "slide_size_in": [13.333, 7.5]}
        self.deck_meta = plan.get("deck", {})
        self.lang = self.deck_meta.get("language") or manifest.get("constraints", {}).get("language") or "en"
        self.body_font = theme["fonts"]["body"]
        self.title_font = theme["fonts"]["title"]
        all_text = json.dumps(plan, ensure_ascii=False)
        if has_cjk(all_text):
            cjk = pick_cjk_font()
            if cjk:
                self.body_font = self.title_font = cjk
                self.log["fonts"]["cjk_auto"] = cjk
            else:
                self.log["warnings"].append("CJK text present but no CJK font found on this machine; "
                                            "renderer may substitute. Recorded for portability check.")
        self.log["fonts"].update(body=self.body_font, title=self.title_font)

    # ---------- helpers ----------
    def resolve_fig(self, fid):
        if fid in self.inv:
            return self.inv[fid]
        raise SystemExit(f"ERROR: figure id '{fid}' not in extracted inventory "
                         f"({sorted(self.inv)[:20]}...). Fix page_plan.json; do not cite non-existent figures.")

    def note_decision(self, sid, issue, action):
        self.log["decisions"].append({"slide": sid, "issue": issue, "action": action})

    def fit_or_move(self, text, size, w_pt, h_pt, floor, sid, label):
        size2, lines, overflow = textfit.fit_text(text, size, w_pt, h_pt, floor)
        if overflow:
            # keep only the lines that fit at the floor size; full text to notes
            max_lines = max(1, int(h_pt / (size2 * 1.18)))
            if len(lines) > max_lines:
                lines = lines[:max_lines]
                last = lines[-1]
                while last and textfit.text_width_pt(last + "…", size2) > w_pt:
                    last = last[:-1]
                lines[-1] = (last + "…") if last else "…"
            self.note_decision(sid, f"{label} overflows at floor {floor}pt",
                               "truncated to fit; full text moved to speaker notes")
            return size2, lines, text
        return size2, lines, None

    # ---------- main ----------
    def build(self):
        from pptx import Presentation
        from pptx.util import Inches, Pt, Emu
        from pptx.dml.color import RGBColor
        from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

        self.Presentation, self.Inches, self.Pt = Presentation, Inches, Pt
        self.RGBColor, self.PP_ALIGN, self.MSO_ANCHOR = RGBColor, PP_ALIGN, MSO_ANCHOR

        constraints = self.manifest.get("constraints", {})
        max_slides = constraints.get("max_slides")
        slides = self.plan.get("slides", [])
        if max_slides:
            try:
                max_slides = int(max_slides)
            except Exception:
                max_slides = None
        if max_slides and len(slides) > max_slides:
            kept = [s for s in slides if s.get("role") != "backup"]
            dropped = [s.get("id") for s in slides if s.get("role") == "backup"]
            if len(kept) > max_slides:
                raise SystemExit(f"ERROR: plan has {len(kept)} non-backup slides > max_slides={max_slides}; "
                                 "merge or cut slides in page_plan.json (backup slides already dropped).")
            self.note_decision("deck", f"slide budget {max_slides}", f"dropped backup slides: {dropped}")
            slides = kept[:max_slides]
        self.slides = slides

        template = self.manifest.get("template")
        starting = self.manifest.get("starting_deck")
        if self.plan.get("mode") == "adapt" and starting:
            self.log["mode"] = "adapt"
            self.prs = Presentation(starting)
            self.build_adapt()
        elif template:
            self.log["mode"] = "template"
            self.prs = Presentation(template)
            self.layouts = self.introspect_layouts()
            self.build_template()
        else:
            self.log["mode"] = "default"
            self.prs = Presentation()
            self.prs.slide_width = Inches(13.333)
            self.prs.slide_height = Inches(7.5)
            self.build_default()

        os.makedirs(os.path.dirname(os.path.abspath(self.out)), exist_ok=True)
        self.prs.save(self.out)
        self.model["slide_size_in"] = [self.prs.slide_width / 914400, self.prs.slide_height / 914400]
        work = self.manifest.get("work_dir", "/app/work")
        with open(os.path.join(work, "build_model.json"), "w", encoding="utf-8") as f:
            json.dump(self.model, f, ensure_ascii=False, indent=2)
        with open(os.path.join(work, "build_log.json"), "w", encoding="utf-8") as f:
            json.dump(self.log, f, ensure_ascii=False, indent=2)
        print(json.dumps({"mode": self.log["mode"], "slides": len(self.slides),
                          "out": self.out, "decisions": len(self.log["decisions"]),
                          "warnings": self.log["warnings"]}, ensure_ascii=False, indent=2))

    # ---------- template mode ----------
    def introspect_layouts(self):
        layouts = []
        for lay in self.prs.slide_layouts:
            phs = [{"idx": ph.placeholder_format.idx, "type": str(ph.placeholder_format.type),
                    "name": ph.name} for ph in lay.placeholders]
            layouts.append({"name": lay.name, "placeholders": phs, "_lay": lay})
        return layouts

    def choose_layout(self, slide):
        hint = (slide.get("layout_hint") or "").lower()
        role = slide.get("role", "content")
        best = None
        for L in self.layouts:
            name = L["name"].lower()
            types = " ".join(p["type"] for p in L["placeholders"])
            if hint and (hint in name or name in hint):
                return L
            if role == "title" and ("CENTER_TITLE" in types or "title slide" in name or "标题幻灯片" in name):
                return L
            if role == "section" and ("section" in name or "节标题" in name):
                return L
            if "TITLE" in types and ("BODY" in types or "OBJECT" in types):
                best = best or L
        if best:
            return best
        return max(self.layouts, key=lambda L: len(L["placeholders"])) if self.layouts else None

    def build_template(self):
        Inches, Pt, RGBColor = self.Inches, self.Pt, self.RGBColor
        for i, s in enumerate(self.slides):
            L = self.choose_layout(s)
            if L is None:
                raise SystemExit("ERROR: template has no usable layouts")
            slide = self.prs.slides.add_slide(L["_lay"])
            self.log["layout_mapping"].append({"slide": s.get("id"), "layout": L["name"]})
            title_ph = body_ph = pic_ph = None
            for ph in slide.placeholders:
                t = str(ph.placeholder_format.type)
                if "TITLE" in t and title_ph is None:
                    title_ph = ph
                elif "BODY" in t or "OBJECT" in t:
                    body_ph = body_ph or ph
                elif "PICTURE" in t:
                    pic_ph = pic_ph or ph
            headline = s.get("title") or s.get("claim") or ""
            if title_ph is not None:
                self.set_ph_text(title_ph, headline, s, "title", 32, textfit.FONT_FLOOR["title"])
            else:
                self.add_text(slide, headline, 0.5, 0.3, 12.3, 0.9, 30, True,
                              self.theme["colors"]["accent"], s, "title")
            figs = [self.resolve_fig(f) for f in s.get("figures", [])]
            bullets = s.get("bullets", [])
            content = self.content_rect(body_ph, slide)
            if figs:
                self.place_figures(slide, s, figs, content, pic_ph)
                if bullets and body_ph is not None:
                    body_ph.width = int(content["w"] * 0.42 * 914400)
            if bullets and body_ph is not None:
                self.set_ph_bullets(body_ph, bullets, s)
            elif bullets:
                self.add_bullets_box(slide, bullets, content["x"], content["y"],
                                     content["w"] * (0.42 if figs else 1.0), content["h"], s)
            if s.get("table"):
                self.place_table(slide, s, content)
            self.write_notes(slide, s)
            self.record_model_default(slide, s)

    def content_rect(self, body_ph, slide):
        if body_ph is not None:
            return {"x": body_ph.left / 914400, "y": body_ph.top / 914400,
                    "w": body_ph.width / 914400, "h": body_ph.height / 914400}
        sw, sh = self.prs.slide_width / 914400, self.prs.slide_height / 914400
        return {"x": 0.55, "y": 1.5, "w": sw - 1.1, "h": sh - 2.2}

    def set_ph_text(self, ph, text, s, label, size, floor):
        tf = ph.text_frame
        tf.word_wrap = True
        w_pt, h_pt = ph.width / 12700.0, ph.height / 12700.0
        size2, lines, moved = self.fit_or_move(text, size, w_pt, h_pt, floor, s.get("id"), label)
        if moved:
            s.setdefault("_overflow_notes", []).append(f"[{label}] {moved}")
        p = tf.paragraphs[0]
        p.text = "\n".join(lines)
        for r in p.runs:
            r.font.size = self.Pt(size2)
            r.font.bold = True
            r.font.name = self.title_font
        self.model_text(ph, "\n".join(lines), size2, s)

    def set_ph_bullets(self, ph, bullets, s):
        tf = ph.text_frame
        tf.word_wrap = True
        w_pt, h_pt = ph.width / 12700.0, ph.height / 12700.0
        kept = list(bullets)
        size2 = 20
        while kept:
            text = "\n".join(kept)
            size2, lines, ov = textfit.fit_text(text, 20, w_pt, h_pt, textfit.FONT_FLOOR["body"])
            if not ov:
                break
            s.setdefault("_overflow_notes", []).append("[bullet moved to notes] " + kept.pop())
            self.note_decision(s.get("id"), "bullets overflow template placeholder",
                               f"kept {len(kept)}/{len(bullets)}; rest in notes")
        for j, b in enumerate(kept):
            p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
            p.text = b
            p.level = 0
            for r in p.runs:
                r.font.size = self.Pt(size2)
                r.font.name = self.body_font
        self.model_text(ph, "\n".join(kept), size2, s)

    # ---------- default mode ----------
    def build_default(self):
        Inches, Pt, RGBColor = self.Inches, self.Pt, self.RGBColor
        C = self.theme["colors"]
        blank = None
        for lay in self.prs.slide_layouts:
            if len(lay.placeholders) == 0:
                blank = lay
                break
        blank = blank or self.prs.slide_layouts[-1]
        sw, sh = 13.333, 7.5
        for i, s in enumerate(self.slides):
            slide = self.prs.slides.add_slide(blank)
            role = s.get("role", "content")
            if role == "title":
                self.add_text(slide, self.deck_meta.get("title", s.get("claim", "")),
                              0.9, 2.2, sw - 1.8, 1.6, 36, True, C["ink"], s, "title", align="center")
                sub = self.deck_meta.get("subtitle") or s.get("claim") or ""
                if sub:
                    self.add_text(slide, sub, 1.2, 3.9, sw - 2.4, 0.8, 20, False, C["muted"], s, "subtitle", align="center")
                meta = " · ".join(x for x in (self.deck_meta.get("authors"), self.deck_meta.get("venue"),
                                              self.deck_meta.get("date")) if x)
                if meta:
                    self.add_text(slide, meta, 1.2, 5.0, sw - 2.4, 0.6, 14, False, C["muted"], s, "meta", align="center")
            else:
                headline = s.get("title") or s.get("claim") or ""
                self.add_text(slide, headline, 0.55, 0.35, sw - 1.1, 1.0, 28, True, C["accent"], s, "title")
                ln = slide.shapes.add_shape(1, Inches(0.55), Inches(1.32), Inches(sw - 1.1), Pt(2.2))
                ln.fill.solid()
                ln.fill.fore_color.rgb = RGBColor.from_string(C["rule"])
                ln.line.fill.background()
                content = {"x": 0.55, "y": 1.6, "w": sw - 1.1, "h": sh - 2.35}
                figs = [self.resolve_fig(f) for f in s.get("figures", [])]
                if figs:
                    self.place_figures(slide, s, figs, content, None)
                if s.get("bullets"):
                    bw = content["w"] * (0.44 if figs else 1.0)
                    self.add_bullets_box(slide, s["bullets"], content["x"], content["y"], bw, content["h"], s)
                if s.get("table"):
                    self.place_table(slide, s, content)
            footer = self.deck_meta.get("footer") or self.deck_meta.get("title", "")[:60]
            self.add_text(slide, footer, 0.55, sh - 0.42, 8.0, 0.3, 10, False, C["muted"], s, "footer")
            self.add_text(slide, str(i + 1), sw - 1.0, sh - 0.42, 0.5, 0.3, 10, False, C["muted"], s, "pageno", align="right")
            self.write_notes(slide, s)
            self.record_model_default(slide, s)

    # ---------- shared shape helpers ----------
    def add_text(self, slide, text, x, y, w, h, size, bold, color, s, label, align=None):
        Pt, Inches, RGBColor = self.Pt, self.Inches, self.RGBColor
        floor = textfit.FONT_FLOOR.get("title" if label == "title" else "body", 18)
        if label in ("footer", "pageno", "meta", "subtitle", "caption", "source"):
            floor = textfit.FONT_FLOOR["caption"] if label in ("caption", "source") else 9
        size2, lines, moved = self.fit_or_move(text, size, w * 72, h * 72, floor, s.get("id"), label)
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = box.text_frame
        tf.word_wrap = True
        for j, ln in enumerate(lines):
            p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
            p.text = ln
            if align == "center":
                p.alignment = self.PP_ALIGN.CENTER
            elif align == "right":
                p.alignment = self.PP_ALIGN.RIGHT
            for r in p.runs:
                r.font.size = Pt(size2)
                r.font.bold = bold
                r.font.name = self.title_font if label == "title" else self.body_font
                r.font.color.rgb = RGBColor.from_string(color)
        if moved:
            s.setdefault("_overflow_notes", []).append(f"[{label}] {moved}")
        self._model_shapes(s).append({"kind": "text", "x": x, "y": y, "w": w, "h": h,
                                      "text": "\n".join(lines), "size_pt": size2, "bold": bold,
                                      "color": color, "label": label})
        return box

    def add_bullets_box(self, slide, bullets, x, y, w, h, s):
        Pt, Inches, RGBColor = self.Pt, self.Inches, self.RGBColor
        C = self.theme["colors"]
        text = "\n".join("• " + b for b in bullets)
        size2, lines, moved = self.fit_or_move(text, 20, w * 72, h * 72, textfit.FONT_FLOOR["body"], s.get("id"), "bullets")
        if moved:
            # drop trailing bullets until fit; move them to notes
            kept = list(bullets)
            while kept:
                t = "\n".join("• " + b for b in kept)
                _, _, ov = textfit.fit_text(t, size2, w * 72, h * 72, textfit.FONT_FLOOR["body"])
                if not ov:
                    break
                s.setdefault("_overflow_notes", []).append("[bullet moved to notes] " + kept.pop())
            text = "\n".join("• " + b for b in kept)
            size2, lines, _ = textfit.fit_text(text, size2, w * 72, h * 72, textfit.FONT_FLOOR["body"])
            self.note_decision(s.get("id"), "bullets overflow", f"kept {len(kept)}/{len(bullets)}; rest in notes")
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = box.text_frame
        tf.word_wrap = True
        for j, ln in enumerate(lines):
            p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
            p.text = ln
            p.space_after = Pt(8)
            for r in p.runs:
                r.font.size = Pt(size2)
                r.font.name = self.body_font
                r.font.color.rgb = RGBColor.from_string(C["ink"])
        self._model_shapes(s).append({"kind": "text", "x": x, "y": y, "w": w, "h": h,
                                      "text": "\n".join(lines), "size_pt": size2, "label": "bullets"})

    def place_figures(self, slide, s, figs, content, pic_ph):
        Inches = self.Inches
        n = len(figs)
        layout = s.get("figure_layout") or ("right" if n == 1 else "bottom")
        if layout == "right" and n == 1:
            area = {"x": content["x"] + content["w"] * 0.46, "y": content["y"],
                    "w": content["w"] * 0.54, "h": content["h"]}
        elif layout == "full" and n == 1:
            area = dict(content)
        elif n >= 2:
            area = {"x": content["x"], "y": content["y"] + content["h"] * 0.0,
                    "w": content["w"], "h": content["h"] * (0.62 if s.get("bullets") else 1.0)}
            if s.get("bullets"):
                area["y"] = content["y"] + content["h"] * 0.38
        else:
            area = {"x": content["x"], "y": content["y"] + content["h"] * 0.35,
                    "w": content["w"], "h": content["h"] * 0.65}
        per_w = area["w"] / min(n, 2)
        for k, fig in enumerate(figs[:2]):
            ax = area["x"] + (k % 2) * per_w
            ay = area["y"] + (k // 2) * (area["h"] / max(1, (n + 1) // 2))
            aw, ah = per_w - 0.15, area["h"] / max(1, (n + 1) // 2) - 0.45
            cap = f"{fig['kind'].capitalize()} {fig['number']} (p.{fig['page']})"
            img = fig.get("image_path")
            if img and os.path.exists(img):
                try:
                    pic = slide.shapes.add_picture(img, Inches(ax), Inches(ay), width=Inches(aw))
                    if pic.height > Inches(ah):
                        ratio = Inches(ah) / pic.height
                        pic.height = Inches(ah)
                        pic.width = int(pic.width * ratio)
                    pic.left = Inches(ax + (aw - pic.width / 914400) / 2)
                    self._model_shapes(s).append({"kind": "image", "x": pic.left / 914400, "y": ay,
                                                  "w": pic.width / 914400, "h": pic.height / 914400,
                                                  "image_path": img, "label": fig["id"]})
                except Exception as e:
                    self.log["warnings"].append(f"image insert failed for {fig['id']}: {e}")
                    img = None
            if not img:
                self.add_text(slide, f"[{cap}: image not extractable — see original paper]",
                              ax, ay, aw, 0.6, 14, False, self.theme["colors"]["muted"], s, "caption")
                self.note_decision(s.get("id"), f"{fig['id']} has no extractable image",
                                   "honest placeholder text; cite page in evidence map")
            self.add_text(slide, cap + " — " + fig.get("caption", "")[:70],
                          ax, ay + ah + 0.05, aw, 0.5, 11, False, self.theme["colors"]["muted"], s, "source")

    def place_table(self, slide, s, content):
        Inches, Pt = self.Inches, self.Pt
        spec = s["table"]
        fig = self.resolve_fig(spec["id"]) if spec.get("id") else None
        rows = spec.get("rows")  # explicit model-provided rows take precedence
        # Prefer the published table image: faithful reproduction, zero transcription
        # risk for numbers/units. Native rows are a fallback when no image exists.
        if not rows and fig and fig.get("image_path") and os.path.exists(fig["image_path"]):
            self.place_figures(slide, s, [fig], content, None)
            self.note_decision(s.get("id"), "table shown as published image",
                               "faithful crop; machine-readable rows remain in tables.json")
            return
        if not rows and fig:
            tj = load_json(os.path.join(self.manifest.get("work_dir", "/app/work"),
                                        "source", fig.get("source_tag", ""), "tables.json"), [])
            for t in tj:
                if t.get("id") == fig["id"] and t.get("rows"):
                    rows = t["rows"]
                    break
        maxr = int(spec.get("max_rows", 8))
        if rows:
            rows = rows[:maxr]
            ncols = max(len(r) for r in rows)
            shp = slide.shapes.add_table(len(rows), ncols,
                                         Inches(content["x"]), Inches(content["y"] + content["h"] * 0.45),
                                         Inches(content["w"]), Inches(min(3.0, 0.32 * len(rows))))
            tbl = shp.table
            for ri, row in enumerate(rows):
                for ci in range(ncols):
                    cell = tbl.cell(ri, ci)
                    cell.text = str(row[ci]) if ci < len(row) and row[ci] is not None else ""
                    for p in cell.text_frame.paragraphs:
                        for r in p.runs:
                            r.font.size = Pt(13)
                            r.font.name = self.body_font
            self.note_decision(s.get("id"), "table rendered natively", f"{len(rows)} rows (max_rows={maxr})")
        elif fig and fig.get("image_path"):
            self.place_figures(slide, s, [fig], content, None)
        else:
            self.add_text(slide, f"[Table {spec.get('id')}: data not extractable — see paper]",
                          content["x"], content["y"] + content["h"] * 0.5, content["w"], 0.5,
                          14, False, self.theme["colors"]["muted"], s, "caption")

    def write_notes(self, slide, s):
        notes = s.get("notes", "")
        extra = s.get("_overflow_notes", [])
        if extra:
            notes += "\n\n[Content moved here due to slide space limits]\n" + "\n".join(extra)
        if notes.strip():
            slide.notes_slide.notes_text_frame.text = notes

    def _model_shapes(self, s):
        sid = s.get("id")
        for m in self.model["slides"]:
            if m["id"] == sid:
                return m["shapes"]
        m = {"id": sid, "role": s.get("role"), "claim": s.get("claim"), "shapes": []}
        self.model["slides"].append(m)
        return m["shapes"]

    def model_text(self, ph, text, size, s):
        self._model_shapes(s).append({"kind": "text", "x": ph.left / 914400, "y": ph.top / 914400,
                                      "w": ph.width / 914400, "h": ph.height / 914400,
                                      "text": text, "size_pt": size, "label": "placeholder"})

    def record_model_default(self, slide, s):
        self._model_shapes(s)  # ensure entry exists

    # ---------- adapt mode ----------
    def build_adapt(self):
        for s in self.slides:
            amap = s.get("adapt")
            if not amap:
                self.log["warnings"].append(f"slide {s.get('id')} has no adapt mapping; skipped")
                continue
            idx = int(amap.get("slide_index", 0))
            if idx >= len(self.prs.slides):
                raise SystemExit(f"ERROR: adapt slide_index {idx} out of range")
            slide = self.prs.slides[idx]
            for name, new_text in (amap.get("shapes") or {}).items():
                target = None
                for shp in slide.shapes:
                    if shp.name == name:
                        target = shp
                        break
                if target is None or not target.has_text_frame:
                    self.log["warnings"].append(f"shape '{name}' not found on slide {idx}")
                    continue
                tf = target.text_frame
                if tf.paragraphs and tf.paragraphs[0].runs:
                    tf.paragraphs[0].runs[0].text = new_text
                    for r in tf.paragraphs[0].runs[1:]:
                        r.text = ""
                    for p in tf.paragraphs[1:]:
                        for r in p.runs:
                            r.text = ""
                else:
                    tf.text = new_text
                self.note_decision(s.get("id"), f"adapted shape '{name}' on slide {idx}", "text replaced, formatting preserved")
            self.write_notes(slide, s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--theme", default=os.path.join(SKILL_ROOT, "assets", "default_theme.json"))
    args = ap.parse_args()
    plan = load_json(args.plan)
    manifest = load_json(args.manifest)
    theme = load_json(args.theme)
    if not plan or not manifest:
        raise SystemExit("ERROR: plan or manifest missing/unreadable")
    try:
        import pptx  # noqa: F401
    except ImportError:
        print("python-pptx unavailable -> zero-dependency OOXML fallback (default theme only)", file=sys.stderr)
        import fallback_pptx
        fallback_pptx.build(plan, manifest, theme, args.out)
        return
    DeckBuilder(plan, manifest, theme, args.out).build()


if __name__ == "__main__":
    main()