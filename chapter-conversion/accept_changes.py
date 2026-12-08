"""Accept all tracked changes in a .docx: accept_changes.py IN.docx OUT.docx"""
import re
import sys
import zipfile

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


def q(t):
    return f"{{{W}}}{t}"


DROP_WITH_CONTENT = ("del", "moveFrom")
UNWRAP = ("ins", "moveTo")
DROP_MARKERS = ("rPrChange", "pPrChange", "sectPrChange", "tblPrChange", "trPrChange", "tcPrChange",
                "tblGridChange", "numberingChange", "moveFromRangeStart", "moveFromRangeEnd",
                "moveToRangeStart", "moveToRangeEnd", "customXmlDelRangeStart", "customXmlDelRangeEnd",
                "customXmlInsRangeStart", "customXmlInsRangeEnd")


def accept(root):
    stats = {"deleted": 0, "inserted": 0, "merged_paragraphs": 0, "format_changes": 0}
    # paragraph marks: inserted -> just drop marker; deleted -> merge with next paragraph
    for p in list(root.iter(q("p"))):
        rpr = p.find("w:pPr/w:rPr", NS)
        if rpr is None:
            continue
        for ins in rpr.findall("w:ins", NS):
            rpr.remove(ins)
        dels = rpr.findall("w:del", NS)
        if not dels:
            continue
        for d in dels:
            rpr.remove(d)
        nxt = p.getnext()
        if nxt is not None and nxt.tag == q("p"):
            content = [c for c in p if c.tag != q("pPr")]
            anchor = nxt.find("w:pPr", NS)
            pos = 0 if anchor is None else list(nxt).index(anchor) + 1
            for c in reversed(content):
                nxt.insert(pos, c)
            p.getparent().remove(p)
            stats["merged_paragraphs"] += 1
    for tag in DROP_MARKERS:
        for el in list(root.iter(q(tag))):
            el.getparent().remove(el)
            if tag.endswith("Change"):
                stats["format_changes"] += 1
    for tag in DROP_WITH_CONTENT:
        for el in list(root.iter(q(tag))):
            if el.getparent() is not None:
                el.getparent().remove(el)
                stats["deleted"] += 1
    for tag in UNWRAP:
        for el in list(root.iter(q(tag))):
            parent = el.getparent()
            if parent is None:
                continue
            i = list(parent).index(el)
            for c in reversed(list(el)):
                parent.insert(i, c)
            parent.remove(el)
            stats["inserted"] += 1
    return stats


src, dst = sys.argv[1], sys.argv[2]
zin = zipfile.ZipFile(src)
parser = etree.XMLParser(remove_blank_text=False, resolve_entities=False, no_network=True, huge_tree=True)
total = {}
with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
    for info in zin.infolist():
        data = zin.read(info.filename)
        if re.match(r"^word/(document|footnotes|endnotes|header\d*|footer\d*|numbering|styles)\.xml$", info.filename):
            root = etree.fromstring(data, parser)
            for k, v in accept(root).items():
                total[k] = total.get(k, 0) + v
            data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        elif info.filename == "word/settings.xml":
            data = re.sub(rb"<w:trackRevisions[^>]*/>", b"", data)
        zout.writestr(info, data)
print(src.split("/")[-1], total)
