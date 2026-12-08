"""Run docx_layout on every chapter in chapters.json; print name, sha256 and a short report."""
import hashlib
import json
import sys
import zipfile

import argparse
import os

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docx_layout as dl  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--src", default="src", help="folder with the source .docx files")
ap.add_argument("--out", default="out", help="folder for the processed .docx files")
ap.add_argument("--chapters", default=os.path.join(HERE, "chapters.json"))
ap.add_argument("only", nargs="*", help="process only these source files")
args = ap.parse_args()
SRC, OUT = args.src.rstrip("/") + "/", args.out.rstrip("/") + "/"
os.makedirs(OUT, exist_ok=True)
only = set(args.only)

for ch in json.load(open(args.chapters)):
    if only and ch["src"] not in only:
        continue
    src = SRC + ch["src"]
    # file name: APA authors – title (+ subtitle)
    doc = dl.etree.fromstring(zipfile.ZipFile(src).read("word/document.xml"),
                              dl.etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True))
    texted = [dl.text_of(p).strip() for p in doc.find("w:body", dl.NS).findall("w:p", dl.NS) if dl.text_of(p).strip()]
    title = ch.get("name") or texted[ch["spec"]["title"]]
    if not ch.get("name") and ch["spec"].get("sub"):
        sub = " ".join(texted[i] for i in ch["spec"]["sub"])
        title = title.rstrip(":").rstrip() + ": " + sub
    title = " ".join(title.split()).rstrip(".").rstrip()
    name = f"{ch['apa']} – {title}"
    dst = OUT + ch["src"]
    rep = dl.process(src, dst, ch["authors"], ch["spec"], "Garamond")
    sha = hashlib.sha256(open(dst, "rb").read()).hexdigest()
    print(json.dumps({"src": ch["src"], "name": name, "sha": sha, "path": dst,
                      "comments": rep["comments"], "empty": rep["empty_paragraphs_removed"],
                      "tracked": rep["tracked_changes"], "sections": rep["section_breaks"],
                      "removed": rep["removed_text"], "refs": rep["refs"],
                      "structure": rep["structure"][:4] + ["…"] + rep["structure"][-2:]}, ensure_ascii=False))
