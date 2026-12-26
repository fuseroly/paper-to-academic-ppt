import sys, json, os, subprocess, shutil
sk = r"D:\bohrium\workspace\workspace-02\ppt-c7b80f0d\skill"
tr = r"D:\bohrium\workspace\workspace-02\ppt-c7b80f0d\testrun"
sys.path.insert(0, os.path.join(sk, "scripts"))
from pptx import Presentation
from pptx.util import Inches, Pt

# Build a template with named layouts (tests layout_hint matching); the master
# carries a fixed hash that build_deck must preserve byte-identical.
prs = Presentation()
for lay in prs.slide_layouts:
    if lay.name == "Title and Content":
        lay.name = "Academic Content"
    if lay.name == "Title Slide":
        lay.name = "Academic Title"
tpl = os.path.join(tr, "template.pptx")
prs.save(tpl)
print("template saved, layouts:", [l.name for l in prs.slide_layouts])

# manifest variant pointing at template
manifest = json.load(open(os.path.join(tr, "work", "case_manifest.json"), encoding="utf-8"))
manifest["template"] = tpl
m2 = os.path.join(tr, "work", "case_manifest_tpl.json")
json.dump(manifest, open(m2, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

out = os.path.join(tr, "out", "template_deck.pptx")
r = subprocess.run([sys.executable, os.path.join(sk, "scripts", "build_deck.py"),
                    "--plan", os.path.join(tr, "work", "page_plan.json"),
                    "--manifest", m2, "--out", out], capture_output=True, text=True)
print("BUILD:", r.stdout.strip()[:400], r.stderr.strip()[:200])
# validate with template manifest (template-integrity check)
v = subprocess.run([sys.executable, os.path.join(sk, "scripts", "validate_deck.py"),
                    "--pptx", out, "--plan", os.path.join(tr, "work", "page_plan.json"),
                    "--work", os.path.join(tr, "work"), "--manifest", m2], capture_output=True, text=True)
rep = json.loads(v.stdout)
ti = [c for c in rep["checks"] if c["name"] == "template-integrity"][0]
lm = [c for c in rep["checks"] if c["name"] == "slide-budget"][0]
print("TEMPLATE-INTEGRITY:", ti["status"], ti["details"])
print("verdict:", rep["verdict"], "hard:", rep["hard_failures"])
# confirm layout mapping used template layouts
bl = json.load(open(os.path.join(tr, "work", "build_log.json"), encoding="utf-8"))
print("mode:", bl["mode"], "layout_mapping sample:", bl["layout_mapping"][:3])