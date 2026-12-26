import sys, os, subprocess, json
sk = r"D:\bohrium\workspace\workspace-02\ppt-c7b80f0d\skill"
tr = r"D:\bohrium\workspace\workspace-02\ppt-c7b80f0d\testrun"
import pymupdf as fitz
# create encrypted PDF
doc = fitz.open(os.path.join(tr, "paper.pdf"))
enc = os.path.join(tr, "encrypted.pdf")
doc.save(enc, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="secret")
doc.close()
r = subprocess.run([sys.executable, os.path.join(sk, "scripts", "extract_pdf.py"),
                    "--pdf", enc, "--work", os.path.join(tr, "work_enc")],
                   capture_output=True, text=True)
print("ENCRYPTED exit:", r.returncode)
print("ENCRYPTED msg:", (r.stderr.strip() or r.stdout.strip())[:200])
# CJK font detection
sys.path.insert(0, os.path.join(sk, "scripts"))
import build_deck
print("CJK font available:", build_deck.pick_cjk_font())
print("has_cjk test:", build_deck.has_cjk("论文转学术PPT"), build_deck.has_cjk("hello"))