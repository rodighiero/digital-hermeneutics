"""Summarize a read_doc JSON against the house style: verify.py DOC.json"""
import json
import sys
from collections import Counter

d = json.load(open(sys.argv[1]))
d = d.get("content", d)
t = d["tabs"][0]["documentTab"] if "tabs" in d else d


def runs_of(content):
    for el in content:
        if "paragraph" in el:
            for e in el["paragraph"]["elements"]:
                if "textRun" in e:
                    yield e["textRun"]
        elif "table" in el:
            for row in el["table"]["tableRows"]:
                for cell in row["tableCells"]:
                    yield from runs_of(cell["content"])


def font_counter(content):
    c = Counter()
    for r in runs_of(content):
        if not r["content"].strip():
            continue
        s = r.get("textStyle", {})
        c[(s.get("weightedFontFamily", {}).get("fontFamily", "inherit"), s.get("fontSize", {}).get("magnitude", "inherit"))] += 1
    return dict(c)


body = t["body"]["content"]
paras = [el for el in body if "paragraph" in el]
empty = [el for el in paras if not "".join(e.get("textRun", {}).get("content", "") for e in el["paragraph"]["elements"]).strip()
         and all("textRun" in e for e in el["paragraph"]["elements"])]
breaks = sum(1 for el in paras for e in el["paragraph"]["elements"] if "pageBreak" in e)
styles = Counter()
for el in paras:
    ps = el["paragraph"]["paragraphStyle"]
    styles[(ps.get("namedStyleType"), ps.get("alignment"), ps.get("lineSpacing"))] += 1

print("title:", d["title"])
print("comments:", d.get("commentsViewMode"), "| paragraphs:", len(paras), "| empty:", len(empty),
      "(last para is always empty)" if empty and empty[-1] is paras[-1] else "", "| page breaks:", breaks,
      "| sections:", sum(1 for el in body if "sectionBreak" in el))
print("first lines:")
for el in paras[:3]:
    ps = el["paragraph"]["paragraphStyle"]
    txt = "".join(e.get("textRun", {}).get("content", "") for e in el["paragraph"]["elements"]).strip()
    print(f"   {ps.get('namedStyleType')}/{ps.get('alignment')}: {txt[:70]}")
print("paragraph styles (named, align, spacing):", dict(styles))
print("body fonts:", font_counter(body))
fn = Counter()
for f in (t.get("footnotes") or {}).values():
    fn.update(font_counter(f["content"]))
print("footnotes:", len(t.get("footnotes") or {}), dict(fn))
for kind in ("headers", "footers"):
    for sid, seg in (t.get(kind) or {}).items():
        items = []
        for el in seg["content"]:
            if "paragraph" in el:
                for e in el["paragraph"]["elements"]:
                    s = (e.get("textRun") or e.get("autoText") or {}).get("textStyle", {})
                    items.append((e.get("autoText", {}).get("type") or e.get("textRun", {}).get("content", "").strip() or "⏎",
                                  s.get("weightedFontFamily", {}).get("fontFamily"), s.get("fontSize", {}).get("magnitude")))
        print(f"{kind} {sid}: {len([x for x in seg['content'] if 'paragraph' in x])} para(s) {items}")
headings = [("".join(e.get("textRun", {}).get("content", "") for e in el["paragraph"]["elements"]).strip()[:50])
            for el in paras if el["paragraph"]["paragraphStyle"].get("namedStyleType", "").startswith(("HEADING", "TITLE"))]
print("headings/title:", headings)
