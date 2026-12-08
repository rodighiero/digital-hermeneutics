"""Print title/heading candidates of each .docx: candidates.py FILE..."""
import re
import sys
import zipfile

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
REFS = re.compile(r"^(references|bibliography|works cited|reference list|literature|sources)\b", re.I)

for path in sys.argv[1:]:
    z = zipfile.ZipFile(path)
    doc = etree.fromstring(z.read("word/document.xml"), etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True))
    body = doc.find("w:body", NS)
    paras = []
    for p in body.iter(f"{{{W}}}p"):
        if p.getparent() is not body:
            continue
        txt = "".join(t.text or "" for t in p.iter(f"{{{W}}}t")).strip()
        if not txt:
            continue
        sty = p.find("w:pPr/w:pStyle", NS)
        sty = sty.get(f"{{{W}}}val") if sty is not None else ""
        bold = any(r.find("w:rPr/w:b", NS) is not None and r.find("w:rPr/w:b", NS).get(f"{{{W}}}val") not in ("0", "false")
                   for r in p.findall("w:r", NS) if (r.find("w:t", NS) is not None))
        paras.append((txt, sty, bold))
    name = path.split("/")[-1]
    print(f"=== {name} ({len(paras)} paras, comments={'word/comments.xml' in z.namelist()})")
    for i, (txt, sty, bold) in enumerate(paras[:4]):
        print(f"  {i:3} {sty[:10]:10} {'B' if bold else ' '} {txt[:110]}")
    for i, (txt, sty, bold) in enumerate(paras[4:], 4):
        if REFS.match(txt) and len(txt) < 40:
            print(f"  {i:3} REFS       {txt[:60]}  (+{len(paras) - i - 1} after)")
            break
        if len(txt) <= 110 and (bold or "eading" in sty or re.match(r"^(\d+(\.\d+)*\.?|[IVX]+\.)\s", txt)):
            print(f"  {i:3} {sty[:10]:10} {'B' if bold else ' '} {txt}")
