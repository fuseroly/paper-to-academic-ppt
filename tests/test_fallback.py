import sys, json, os
sk = r"D:\bohrium\workspace\workspace-02\ppt-c7b80f0d\skill"
tr = r"D:\bohrium\workspace\workspace-02\ppt-c7b80f0d\testrun"
sys.path.insert(0, os.path.join(sk, "scripts"))
import fallback_pptx
plan = json.load(open(os.path.join(tr, "work", "page_plan.json"), encoding="utf-8"))
manifest = json.load(open(os.path.join(tr, "work", "case_manifest.json"), encoding="utf-8"))
theme = json.load(open(os.path.join(sk, "assets", "default_theme.json"), encoding="utf-8"))
out = os.path.join(tr, "out", "fallback.pptx")
fallback_pptx.build(plan, manifest, theme, out)
# round-trip: open with python-pptx
from pptx import Presentation
prs = Presentation(out)
n = len(prs.slides.__iter__.__self__._sldIdLst)
notes_count = sum(1 for s in prs.slides if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip())
pics = sum(1 for s in prs.slides for sh in s.shapes if sh.shape_type == 13)
print("FALLBACK round-trip OK: slides=", len(prs.slides._sldIdLst), "notes=", notes_count, "pictures=", pics)
print("size bytes=", os.path.getsize(out))