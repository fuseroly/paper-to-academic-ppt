"""One-off helper: download a real open-access paper PDF for pipeline testing."""
import os
import urllib.request

url = "https://export.arxiv.org/pdf/1706.03762"
out = r"D:\bohrium\workspace\workspace-02\ppt-c7b80f0d\testrun\paper.pdf"
os.makedirs(os.path.dirname(out), exist_ok=True)
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research pipeline test)"})
with urllib.request.urlopen(req, timeout=240) as r:
    chunks = []
    while True:
        b = r.read(65536)
        if not b:
            break
        chunks.append(b)
    data = b"".join(chunks)
with open(out, "wb") as f:
    f.write(data)
print("HTTP", r.status, len(data), "bytes; magic", data[:5])
print("saved", out)