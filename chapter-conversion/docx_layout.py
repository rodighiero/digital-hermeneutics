"""Prepare a chapter .docx for the Contributors folder.

  docx_layout.py IN.docx OUT.docx --authors "A B, C D" --title PREFIX
                 [--headings PREFIX ...] [--refs PREFIX] [--font Garamond]
  docx_layout.py IN.docx --dump      (numbered list of non-empty body paragraphs)

What it does (text is never changed):
  * removes comments (anchors, references, comment parts)
  * removes empty paragraphs, page breaks and page-break-before
  * inserts the author line above the title
  * house style: one font everywhere (body 12, title 18 bold, headings 14 bold,
    footnotes 10, page numbers 10); body justified 1.5 with 8pt after;
    block quotes indented 0.5in; references hanging 0.5in, single spaced
"""
import argparse
import copy
import re
import sys
import zipfile

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


def q(tag):
    return f"{{{W}}}{tag}"


def text_of(p):
    return "".join(t.text or "" for t in p.iter(q("t")))


KEEP_CONTENT = {q(x) for x in ("drawing", "pict", "object", "footnoteReference", "endnoteReference",
                                "fldSimple", "instrText", "sym", "oMath", "oMathPara")}


def is_empty(p):
    if text_of(p).strip():
        return False
    for el in p.iter():
        if el.tag in KEEP_CONTENT:
            return False
        if el.tag.endswith("}oMath") or el.tag.endswith("}oMathPara"):
            return False
    ppr = p.find("w:pPr", NS)
    if ppr is not None and ppr.find("w:sectPr", NS) is not None:
        return False
    return True


def strip_comments(root):
    n = 0
    for tag in ("commentRangeStart", "commentRangeEnd"):
        for el in root.iter(q(tag)):
            pass
        for el in list(root.iter(q(tag))):
            el.getparent().remove(el)
    for ref in list(root.iter(q("commentReference"))):
        n += 1
        r = ref.getparent()
        r.remove(ref)
        if r.tag == q("r") and all(c.tag == q("rPr") for c in r):
            r.getparent().remove(r)
    return n


def remove_page_breaks(root):
    n = 0
    for br in list(root.iter(q("br"))):
        if br.get(q("type")) == "page":
            br.getparent().remove(br)
            n += 1
    for el in list(root.iter(q("lastRenderedPageBreak"))):
        el.getparent().remove(el)
    for el in list(root.iter(q("pageBreakBefore"))):
        el.getparent().remove(el)
        n += 1
    return n


# ---------- properties ----------

PPR_ORDER = ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr",
             "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap",
             "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd",
             "snapToGrid", "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc",
             "textDirection", "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr",
             "sectPr", "pPrChange"]
RPR_ORDER = ["rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike", "dstrike", "outline",
             "shadow", "emboss", "imprint", "noProof", "snapToGrid", "vanish", "webHidden", "color", "spacing",
             "w", "kern", "position", "sz", "szCs", "highlight", "u", "effect", "bdr", "shd", "fitText",
             "vertAlign", "rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath"]


def ensure(parent, tag, order):
    el = parent.find(f"w:{tag}", NS)
    if el is not None:
        return el
    el = etree.Element(q(tag))
    idx = order.index(tag)
    pos = 0
    for i, child in enumerate(parent):
        name = etree.QName(child).localname
        if name in order and order.index(name) < idx:
            pos = i + 1
    parent.insert(pos, el)
    return el


def drop(parent, *tags):
    for tag in tags:
        for el in parent.findall(f"w:{tag}", NS):
            parent.remove(el)


def get_ppr(p):
    ppr = p.find("w:pPr", NS)
    if ppr is None:
        ppr = etree.Element(q("pPr"))
        p.insert(0, ppr)
    return ppr


def set_para(p, style_id=None, jc="both", line=360, before=0, after=160, left=0, hanging=0, keep_next=False):
    ppr = get_ppr(p)
    has_num = ppr.find("w:numPr", NS) is not None
    if style_id is not None:
        ensure(ppr, "pStyle", PPR_ORDER).set(q("val"), style_id)
    drop(ppr, "keepNext", "pageBreakBefore", "contextualSpacing")
    if keep_next:
        ensure(ppr, "keepNext", PPR_ORDER)
    sp = ensure(ppr, "spacing", PPR_ORDER)
    sp.attrib.clear()
    sp.set(q("before"), str(before))
    sp.set(q("after"), str(after))
    sp.set(q("line"), str(line))
    sp.set(q("lineRule"), "auto")
    if not has_num:  # list items keep their own indentation
        drop(ppr, "ind")
        ind = ensure(ppr, "ind", PPR_ORDER)
        ind.set(q("left"), str(left))
        ind.set(q("right"), "0")
        if hanging:
            ind.set(q("hanging"), str(hanging))
        else:
            ind.set(q("firstLine"), "0")
    ensure(ppr, "jc", PPR_ORDER).set(q("val"), jc)


def set_run(r, font, size, bold=None, italic=None, black=False):
    rpr = r.find("w:rPr", NS)
    if rpr is None:
        rpr = etree.Element(q("rPr"))
        r.insert(0, rpr)
    drop(rpr, "rFonts")
    f = ensure(rpr, "rFonts", RPR_ORDER)
    for a in ("ascii", "hAnsi", "cs", "eastAsia"):
        f.set(q(a), font)
    drop(rpr, "sz", "szCs")
    ensure(rpr, "sz", RPR_ORDER).set(q("val"), str(size))
    ensure(rpr, "szCs", RPR_ORDER).set(q("val"), str(size))
    for tag, val in (("b", bold), ("i", italic)):
        if val is None:
            continue
        drop(rpr, tag, tag + "Cs")
        if val:
            ensure(rpr, tag, RPR_ORDER)
        else:
            ensure(rpr, tag, RPR_ORDER).set(q("val"), "0")
    if black:
        drop(rpr, "color")
        ensure(rpr, "color", RPR_ORDER).set(q("val"), "000000")


def mark_fonts(root, font, size=None):
    """paragraph-mark run properties (affect empty lines and Google's paragraph font)"""
    for rpr in root.iter(q("rPr")):
        if rpr.getparent().tag != q("pPr"):
            continue
        drop(rpr, "rFonts")
        f = ensure(rpr, "rFonts", RPR_ORDER)
        for a in ("ascii", "hAnsi", "cs", "eastAsia"):
            f.set(q(a), font)
        if size:
            drop(rpr, "sz", "szCs")
            ensure(rpr, "sz", RPR_ORDER).set(q("val"), str(size))
            ensure(rpr, "szCs", RPR_ORDER).set(q("val"), str(size))


def clean_markup(root):
    """Remove review markup: highlights, shading, coloured text (hyperlinks keep their colour)."""
    n = 0
    for tag in ("highlight",):
        for el in list(root.iter(q(tag))):
            el.getparent().remove(el); n += 1
    for el in list(root.iter(q("shd"))):
        if el.getparent().tag in (q("rPr"), q("pPr")):
            el.getparent().remove(el); n += 1
    for el in list(root.iter(q("color"))):
        rpr = el.getparent()
        if rpr.tag != q("rPr"):
            continue
        r = rpr.getparent()
        in_link = any(a.tag == q("hyperlink") for a in r.iterancestors()) if r is not None else False
        style = rpr.find("w:rStyle", NS)
        if in_link or (style is not None and "yperlink" in (style.get(q("val")) or "")):
            continue
        rpr.remove(el); n += 1
    return n


def runs(el):
    return [r for r in el.iter(q("r"))]


# ---------- styles.xml ----------

def style_ids(styles_root):
    out = {}
    for st in styles_root.findall("w:style", NS):
        name = st.find("w:name", NS)
        if name is not None:
            out[name.get(q("val")).lower()] = st.get(q("styleId"))
    return out


def ensure_style(styles_root, name, style_id, outline=None):
    ids = style_ids(styles_root)
    if name in ids:
        return ids[name]
    st = etree.SubElement(styles_root, q("style"))
    st.set(q("type"), "paragraph")
    st.set(q("styleId"), style_id)
    etree.SubElement(st, q("name")).set(q("val"), name)
    etree.SubElement(st, q("basedOn")).set(q("val"), style_ids(styles_root).get("normal", "Normal"))
    etree.SubElement(st, q("qFormat"))
    if outline is not None:
        ppr = etree.SubElement(st, q("pPr"))
        etree.SubElement(ppr, q("outlineLvl")).set(q("val"), str(outline))
    return style_id


def fix_styles(styles_root, font):
    """One font in every style and in the defaults (no theme fonts)."""
    for rf in styles_root.iter(q("rFonts")):
        rf.attrib.clear()
        for a in ("ascii", "hAnsi", "cs", "eastAsia"):
            rf.set(q(a), font)
    dd = styles_root.find("w:docDefaults/w:rPrDefault/w:rPr", NS)
    if dd is not None:
        if dd.find("w:rFonts", NS) is None:
            f = ensure(dd, "rFonts", RPR_ORDER)
            for a in ("ascii", "hAnsi", "cs", "eastAsia"):
                f.set(q(a), font)


# ---------- main ----------

def process(src, dst, authors, spec, font):
    zin = zipfile.ZipFile(src)
    parts = {i.filename: zin.read(i.filename) for i in zin.infolist()}
    infos = {i.filename: i for i in zin.infolist()}
    report = {}

    parser = etree.XMLParser(remove_blank_text=False, resolve_entities=False, no_network=True, huge_tree=True)
    doc = etree.fromstring(parts["word/document.xml"], parser)
    styles = etree.fromstring(parts["word/styles.xml"], parser) if "word/styles.xml" in parts else None

    report["comments"] = strip_comments(doc)
    report["markup"] = clean_markup(doc)
    report["page_breaks"] = remove_page_breaks(doc)
    report["tracked_changes"] = len(doc.findall(".//w:ins", NS)) + len(doc.findall(".//w:del", NS))
    report["section_breaks"] = len([s for s in doc.iter(q("sectPr"))]) - 1

    body = doc.find("w:body", NS)
    removed = 0
    for p in list(body.findall("w:p", NS)) + list(body.findall("w:sdt/w:sdtContent/w:p", NS)):
        if is_empty(p):
            p.getparent().remove(p)
            removed += 1
    for sdt in list(body.findall("w:sdt", NS)):
        c = sdt.find("w:sdtContent", NS)
        if c is None or len(c) == 0:
            body.remove(sdt)
        else:  # unwrap content controls so later passes see the paragraphs
            i = list(body).index(sdt)
            for ch in reversed(list(c)):
                body.insert(i, ch)
            body.remove(sdt)
    report["empty_paragraphs_removed"] = removed

    hids = {}
    title_id = sub_id = None
    if styles is not None:
        title_id = ensure_style(styles, "title", "Title")
        sub_id = ensure_style(styles, "subtitle", "Subtitle")
        for lvl in (1, 2, 3):
            hids[lvl] = ensure_style(styles, f"heading {lvl}", f"Heading{lvl}", outline=lvl - 1)
        fix_styles(styles, font)

    # spec indices count the top-level paragraphs that have text, in original order
    texted = [p for p in body.findall("w:p", NS) if text_of(p).strip()]
    def at(i):
        return texted[i]
    title_p = at(spec["title"])
    subs = {id(at(i)) for i in spec.get("sub", [])}
    levels = {}
    for lvl in (1, 2, 3):
        for i in spec.get(f"h{lvl}", []):
            levels[id(at(i))] = lvl
    refs = spec.get("refs")
    refs = [] if refs is None else (refs if isinstance(refs, list) else [refs])
    refs_ids = {id(at(i)) for i in refs}
    refs_from = id(at(spec["refs_from"])) if spec.get("refs_from") is not None else None
    report["removed_text"] = []
    for i in sorted(spec.get("remove", []), reverse=True):
        p = at(i)
        report["removed_text"].append(text_of(p).strip()[:80])
        body.remove(p)

    # author line
    ap = etree.Element(q("p"))
    r = etree.SubElement(ap, q("r"))
    t = etree.SubElement(r, q("t"))
    t.text = authors
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    title_p.addprevious(ap)

    classes = []
    in_refs = False
    for p in body.findall("w:p", NS):
        txt = text_of(p).strip()
        if p is ap:
            c = "author"
        elif p is title_p:
            c = "title"
        elif id(p) in subs:
            c = "subtitle"
        elif id(p) in refs_ids:
            c, in_refs = "h1", True
        elif id(p) == refs_from:
            c, in_refs = "ref", True
        elif id(p) in levels:
            c, in_refs = f"h{levels[id(p)]}", False
        elif in_refs:
            c = "ref"
        else:
            ind = p.find("w:pPr/w:ind", NS)
            left = 0
            if ind is not None:
                for a in ("left", "start"):
                    v = ind.get(q(a))
                    if v and v.lstrip("-").isdigit():
                        left = int(v)
            c = "quote" if left >= 360 and p.find("w:pPr/w:numPr", NS) is None else "body"
        classes.append((c, p, txt))

    for c, p, _ in classes:
        if c == "author":
            set_para(p, None, jc="center", line=240, before=0, after=120)
        elif c == "title":
            set_para(p, title_id, jc="center", line=240, before=120, after=480 if not subs else 120, keep_next=True)
        elif c == "subtitle":
            set_para(p, sub_id, jc="center", line=240, before=0, after=480, keep_next=True)
        elif c in ("h1", "h2", "h3"):
            lvl = int(c[1])
            set_para(p, hids.get(lvl), jc="left", line=240, before=(360, 280, 240)[lvl - 1], after=(160, 120, 120)[lvl - 1], keep_next=True)
        elif c == "ref":
            set_para(p, None, jc="left", line=240, before=0, after=160, left=720, hanging=720)
        elif c == "quote":
            set_para(p, None, jc="both", line=360, before=0, after=160, left=720)
        else:
            set_para(p, None, jc="both", line=360, before=0, after=160)

    for c, p, _ in classes:
        for r in runs(p):
            if c == "title":
                set_run(r, font, 36, bold=True, italic=False, black=True)
            elif c == "subtitle":
                set_run(r, font, 28, bold=False, italic=True, black=True)
            elif c == "h1":
                set_run(r, font, 28, bold=True, black=True)
            elif c == "h2":
                set_run(r, font, 26, bold=True, black=True)
            elif c == "h3":
                set_run(r, font, 24, bold=True, italic=True, black=True)
            elif c == "author":
                set_run(r, font, 24, bold=False, italic=False, black=True)
            else:
                set_run(r, font, 24)
    # tables: font only
    for tbl in body.findall("w:tbl", NS):
        for r in runs(tbl):
            set_run(r, font, 22)

    mark_fonts(doc, font)
    parts["word/document.xml"] = etree.tostring(doc, xml_declaration=True, encoding="UTF-8", standalone=True)
    if styles is not None:
        parts["word/styles.xml"] = etree.tostring(styles, xml_declaration=True, encoding="UTF-8", standalone=True)

    # footnotes / endnotes
    for name in ("word/footnotes.xml", "word/endnotes.xml"):
        if name not in parts:
            continue
        root = etree.fromstring(parts[name], parser)
        strip_comments(root)
        clean_markup(root)
        for p in root.iter(q("p")):
            set_para(p, None, jc="both", line=240, before=0, after=40)
        for r in runs(root):
            set_run(r, font, 20)
        mark_fonts(root, font, 20)
        parts[name] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    # headers / footers
    for name in list(parts):
        if not re.match(r"word/(header|footer)\d*\.xml$", name):
            continue
        root = etree.fromstring(parts[name], parser)
        strip_comments(root)
        clean_markup(root)
        ps = root.findall("w:p", NS)
        while len(ps) > 1 and is_empty(ps[-1]):
            root.remove(ps[-1])
            ps = ps[:-1]
        for r in runs(root):
            set_run(r, font, 20)
        mark_fonts(root, font, 20)
        parts[name] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    # drop comment parts
    for name in list(parts):
        if re.match(r"^word/comments[A-Za-z]*\.xml$", name) or re.match(r"^word/_rels/comments[A-Za-z]*\.xml\.rels$", name):
            del parts[name]
    if "word/_rels/document.xml.rels" in parts:
        parts["word/_rels/document.xml.rels"] = re.sub(
            rb'<Relationship [^>]*Target="comments[A-Za-z]*\.xml"[^>]*/>', b"", parts["word/_rels/document.xml.rels"])
    parts["[Content_Types].xml"] = re.sub(
        rb'<Override PartName="/word/comments[A-Za-z]*\.xml"[^>]*/>', b"", parts["[Content_Types].xml"])

    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, data in parts.items():
            zout.writestr(infos[name], data)

    counts = {}
    for c, _, _ in classes:
        counts[c] = counts.get(c, 0) + 1
    report["classes"] = counts
    report["structure"] = [f"{c}: {txt[:50]}" for c, _, txt in classes if c not in ("body", "ref", "quote")]
    report["refs"] = counts.get("ref", 0)
    return report


def dump(src):
    doc = etree.fromstring(zipfile.ZipFile(src).read("word/document.xml"), etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True))
    body = doc.find("w:body", NS)
    i = 0
    for el in body:
        if el.tag == q("p"):
            txt = text_of(el).strip()
            if txt:
                ind = el.find("w:pPr/w:ind", NS)
                sty = el.find("w:pPr/w:pStyle", NS)
                print(f"{i:4} [{sty.get(q('val')) if sty is not None else '-'}|{ind.get(q('left')) if ind is not None else ''}] {txt[:90]}")
                i += 1
        elif el.tag == q("tbl"):
            print("     <table>")


if __name__ == "__main__":
    import json
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst", nargs="?")
    ap.add_argument("--dump", action="store_true")
    ap.add_argument("--authors")
    ap.add_argument("--spec", help='JSON: {"title":i,"sub":[..],"h1":[..],"h2":[..],"h3":[..],"refs":i,"remove":[..]}')
    ap.add_argument("--font", default="Garamond")
    a = ap.parse_args()
    if a.dump:
        dump(a.src)
    else:
        print(json.dumps(process(a.src, a.dst, a.authors, json.loads(a.spec), a.font), ensure_ascii=False))
