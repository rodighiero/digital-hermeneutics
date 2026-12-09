"""Extract the running text of each processed chapter into data/chapters.jsonl.

Reads the formatted .docx files produced by ../chapter-conversion (author line first,
Title/Subtitle/Heading styles, references with a hanging indent). Keeps title + body text;
drops the author line, headings, references, footnotes and tables.

    python extract.py --docx /path/to/out [--chapters ../chapter-conversion/chapters.json]
"""
import argparse
import json
import os
import re
import sys
import unicodedata
import zipfile

from lxml import etree

HERE = os.path.dirname(os.path.abspath(__file__))
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True)


def text_of(p):
    return "".join(t.text or "" for t in p.iter(f"{{{W}}}t"))


def slugify(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def style_names(z):
    """Style id -> name: localized Word files use ids like Titre/Titre1 for Title/heading 1."""
    if "word/styles.xml" not in z.namelist():
        return {}
    styles = etree.fromstring(z.read("word/styles.xml"), PARSER)
    out = {}
    for s in styles.findall("w:style", NS):
        name = s.find("w:name", NS)
        if name is not None:
            out[s.get(f"{{{W}}}styleId")] = name.get(f"{{{W}}}val")
    return out


def extract(path):
    z = zipfile.ZipFile(path)
    names = style_names(z)
    root = etree.fromstring(z.read("word/document.xml"), PARSER)
    body = root.find("w:body", NS)
    title, paras, refs = [], [], 0
    first = True
    for p in body.findall("w:p", NS):
        txt = " ".join(text_of(p).split())
        if not txt:
            continue
        if first:  # author line inserted by docx_layout
            first = False
            continue
        style = p.find("w:pPr/w:pStyle", NS)
        style = style.get(f"{{{W}}}val") if style is not None else ""
        style = names.get(style, style)
        style = {"title": "Title", "subtitle": "Subtitle"}.get(style.lower(), style)
        if style.lower().startswith("heading"):
            style = "Heading" + style[7:].strip()
        hanging = p.find("w:pPr/w:ind", NS)
        hanging = hanging.get(f"{{{W}}}hanging") if hanging is not None else None
        if style in ("Title", "Subtitle"):
            title.append(txt)
        elif style.startswith("Heading"):
            continue
        elif hanging == "720":  # references
            refs += 1
        else:
            paras.append(txt)
    return " ".join(title), paras, refs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--docx", required=True, help="folder with the processed chapter .docx files")
    ap.add_argument("--chapters", default=os.path.join(HERE, "..", "chapter-conversion", "chapters.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "data", "chapters.jsonl"))
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    n = 0
    with open(a.out, "w") as f:
        for ch in json.load(open(a.chapters)):
            path = os.path.join(a.docx, ch["src"])
            if not os.path.exists(path):
                print(f"missing: {path}", file=sys.stderr)
                continue
            title, paras, refs = extract(path)
            text = "\n".join(paras)
            rec = {"slug": slugify(ch["apa"].split(",")[0]), "src": ch["src"], "title": title,
                   "authors": ch["authors"], "apa": ch["apa"], "text": text,
                   "words": len(text.split()), "paragraphs": len(paras), "refs_dropped": refs}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"{rec['slug']:<18} {rec['words']:>6} words {len(paras):>4} paras {refs:>4} refs  {title[:60]}")
            n += 1
    print(f"{n} chapters -> {a.out}")


if __name__ == "__main__":
    main()
