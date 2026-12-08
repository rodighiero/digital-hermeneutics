"""Render network.json as a standalone, self-contained HTML figure (clusters.html).

The positions, links and clusters are the ones build.py baked; nothing is recomputed.
Black and white: each cluster is a pebble drawn as a dotted outline and a numbered badge; the legend gives its terms, size
and mean within-group similarity. Hover gives each chapter's details.

    python render.py [--net network.json] [--out clusters.html]
"""
import argparse
import html
import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
HULL = 18         # pebble padding: clearance kept around every chapter dot


def esc(s):
    return html.escape(str(s), quote=True)


def surname(n):
    return n["apa"].split(",")[0] + (" et al." if "&" in n["apa"] else "")



def pebble(points, pad=HULL, n=72):
    """A smooth pebble around `points`: the hull of a disc of radius `pad` around each
    point, resampled evenly; its radius from the centroid is averaged with its
    neighbours until no corner is left, then scaled up just enough that the hull fits
    inside again; drawn as a closed Catmull-Rom curve."""
    ring = [(x + pad * math.cos(2 * math.pi * k / 24), y + pad * math.sin(2 * math.pi * k / 24))
            for x, y in points for k in range(24)]
    hp = hull(ring)
    cx = sum(x for x, _ in hp) / len(hp)
    cy = sum(y for _, y in hp) / len(hp)
    # resample the hull evenly along its perimeter
    segs = [(hp[i], hp[(i + 1) % len(hp)]) for i in range(len(hp))]
    lens = [math.dist(a, b) for a, b in segs]
    total = sum(lens)
    pts, si, acc = [], 0, 0.0
    for k in range(n):
        t = total * k / n
        while acc + lens[si] < t:
            acc += lens[si]
            si += 1
        (ax, ay), (bx, by) = segs[si]
        f = (t - acc) / lens[si] if lens[si] else 0
        pts.append((ax + (bx - ax) * f, ay + (by - ay) * f))
    # smooth the radial profile, then grow it back over the hull
    ang = [math.atan2(y - cy, x - cx) for x, y in pts]
    rad0 = [math.dist(p, (cx, cy)) for p in pts]
    rad, w = rad0[:], n // 18
    for _ in range(2):
        rad = [sum(rad[(i + j) % n] for j in range(-w, w + 1)) / (2 * w + 1) for i in range(n)]
    grow = max(r0 / r for r0, r in zip(rad0, rad))
    pts = [(cx + r * grow * math.cos(t), cy + r * grow * math.sin(t)) for r, t in zip(rad, ang)]
    # closed Catmull-Rom → cubic Bézier
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f"C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d + "Z", min(y for _, y in pts)


def hull(points):
    """Convex hull (monotone chain), counter-clockwise."""
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--net", default=os.path.join(HERE, "network.json"))
    ap.add_argument("--sims", default=os.path.join(HERE, "public", "sims", "gte-base-en-v1-5-512.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "clusters.html"))
    a = ap.parse_args()

    net = json.load(open(a.net))
    nodes, links, clusters = net["nodes"], net["links"], net["clusters"]
    sim = np.array(json.load(open(a.sims)))
    baseline = float(np.median(sim[np.triu_indices(len(sim), 1)]))
    w, h = net["canvas"]["w"], net["canvas"]["h"]
    title = {n["slug"]: n for n in nodes}

    svg = []
    # islands: pebbles
    top = {}
    for c in clusters:
        d, top[c["id"]] = pebble([(title[s]["x"], title[s]["y"]) for s in c["slugs"]])
        svg.append(f'<path class="island" data-c="{c["id"]}" d="{d}"/>')
    # links: solid inside a cluster, dashed between clusters
    for l in links:
        s, t = nodes[l["source"]], nodes[l["target"]]
        cls = "link bridge" if l.get("bridge") else "link"
        svg.append(f'<line class="{cls}" data-s="{l["source"]}" data-t="{l["target"]}" '
                   f'x1="{s["x"]}" y1="{s["y"]}" x2="{t["x"]}" y2="{t["y"]}"/>')
    # badges: cluster number above each island
    badges = []
    for c in clusters:
        xs = [title[s]["x"] for s in c["slugs"]]
        bx, by = sum(xs) / len(xs), top[c["id"]] - 11
        badges.append((bx - 9, by - 9, bx + 9, by + 9))
        svg.append(f'<g class="badge" data-c="{c["id"]}"><circle cx="{bx:.1f}" cy="{by:.1f}" r="8"/>'
                   f'<text x="{bx:.1f}" y="{by + 3.5:.1f}">{c["id"] + 1}</text></g>')
    # nodes + name labels, each placed where it overlaps the fewest dots and labels
    centre = {}
    for c in clusters:
        xs = [title[s]["x"] for s in c["slugs"]]
        centre[c["id"]] = sum(xs) / len(xs)
    radius = [3.5 + math.sqrt(n["words"]) / 40 for n in nodes]
    boxes = [(n["x"] - radius[i] - 2, n["y"] - radius[i] - 2, n["x"] + radius[i] + 2, n["y"] + radius[i] + 2)
             for i, n in enumerate(nodes)] + badges

    def overlap(b):
        t = 0
        for o in boxes:
            dx = min(b[2], o[2]) - max(b[0], o[0])
            dy = min(b[3], o[3]) - max(b[1], o[1])
            if dx > 0 and dy > 0:
                t += dx * dy
        return t

    labels = []
    for i, n in enumerate(nodes):
        r, x, y = radius[i], n["x"], n["y"]
        tw, th = len(surname(n)) * 5.4 + 2, 11
        right = (x + r + 3, y + 3.5, "start", (x + r + 3, y - 6, x + r + 3 + tw, y + 5))
        left = (x - r - 3, y + 3.5, "end", (x - r - 3 - tw, y - 6, x - r - 3, y + 5))
        above = (x, y - r - 4, "middle", (x - tw / 2, y - r - 4 - th + 2, x + tw / 2, y - r - 2))
        below = (x, y + r + 11, "middle", (x - tw / 2, y + r + 2, x + tw / 2, y + r + 2 + th))
        outward = n["cluster"] is not None and x < centre[n["cluster"]] - 1
        cands = [left, right] if outward else [right, left]
        cands += [above, below]
        # stable preference: first candidate unless another overlaps clearly less
        best = min(cands, key=lambda cd: overlap(cd[3]) + cands.index(cd) * 0.5)
        boxes.append(best[3])
        labels.append(best)
    for i, n in enumerate(nodes):
        r, c = radius[i], n["cluster"]
        tx, ty, anchor, _ = labels[i]
        svg.append(f'<g class="node" data-i="{i}" data-c="{c}" tabindex="0">'
                   f'<circle class="hit" cx="{n["x"]}" cy="{n["y"]}" r="12"/>'
                   f'<circle class="dot" cx="{n["x"]}" cy="{n["y"]}" r="{r:.1f}"/>'
                   f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="{anchor}">{esc(surname(n))}</text></g>')
    # crop to what is drawn
    x0 = min(b[0] for b in boxes) - 2 * HULL; y0 = min(b[1] for b in boxes) - 2 * HULL
    x1 = max(b[2] for b in boxes) + 2 * HULL; y1 = max(b[3] for b in boxes) + 2 * HULL

    legend = []
    for c in clusters:
        weak = c["cohesion"] < baseline + 0.02
        legend.append(
            f'<li data-c="{c["id"]}" tabindex="0"><span class="no">{c["id"] + 1}</span>'
            f'<span><b>{esc(", ".join(c["terms"]))}</b><br>'
            f'<span class="meta">{c["size"]} chapters · similarity {c["cohesion"]:.2f}'
            f'{" · close to the book average" if weak else ""}</span></span></li>')

    data = {"nodes": [{"title": n["title"], "authors": n["authors"], "cluster": n["cluster"],
                       "related": [[title[r["slug"]]["apa"].split(",")[0], r["sim"]] for r in n["related"]]}
                      for n in nodes],
            "clusters": [{"terms": c["terms"], "cohesion": c["cohesion"]} for c in clusters]}

    vb = f"{x0:.0f} {y0:.0f} {x1 - x0:.0f} {y1 - y0:.0f}"
    p = net["params"]
    note = (f"{len(nodes)} chapters in {len(clusters)} groups of equal size, chosen to maximise the similarity "
            f"within each group (embedding: {p['model'].split('/')[-1]}). Solid lines: each group's strongest "
            f"connections; dashed: each group's link to its most similar group. Dot size: chapter length. "
            f"Similarity is the mean cosine within a group; any two chapters of the book score {baseline:.2f} "
            f"on average.")

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Digital Hermeneutics Handbook – chapter clusters</title>
<style>
:root {{ color-scheme: light; --bg:#ffffff; --fg:#0b0b0b; --muted:#6b6b6b; --line:#c2c2c2; --grid:#e7e7e7; --ring:#ffffff; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--bg); color: var(--fg); font: 14px/1.45 system-ui, -apple-system, sans-serif; }}
main {{ max-width: 1180px; margin: 0 auto; padding: 1.5rem; }}
h1 {{ font-size: 1.25rem; margin: 0; }}
.sub {{ color: var(--muted); margin: .2rem 0 1rem; max-width: 70ch; }}
.fig {{ display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 1.5rem; align-items: start; }}
@media (max-width: 860px) {{ .fig {{ grid-template-columns: 1fr; }} }}
svg {{ width: 100%; height: auto; display: block; }}
.island {{ fill: none; stroke: #8a8a8a; stroke-width: 1.4; stroke-linecap: round; stroke-dasharray: 0 4; }}
.island.dim {{ opacity: .3; }}
.link {{ stroke: var(--line); stroke-width: 1.5; }}
.link.bridge {{ stroke-dasharray: 3 4; }}
.dot {{ fill: var(--fg); stroke: var(--ring); stroke-width: 2; }}
.hit {{ fill: transparent; }}
.node {{ cursor: pointer; outline: none; }}
.node text {{ font-size: 10px; fill: var(--fg); paint-order: stroke; stroke: var(--bg); stroke-width: 3px; stroke-linejoin: round; }}
.badge circle {{ fill: var(--bg); stroke: var(--fg); stroke-width: 1.2; }}
.badge text {{ font-size: 9.5px; font-weight: 700; fill: var(--fg); text-anchor: middle; }}
.dim {{ opacity: .15; }}
.link.on {{ stroke: var(--fg); }}
svg * {{ transition: opacity .12s; }}
#legend {{ list-style: none; margin: 0; padding: 0; }}
#legend li {{ display: flex; gap: .6rem; padding: .45rem .3rem; border-radius: 4px; cursor: default; }}
#legend li:hover, #legend li:focus {{ background: color-mix(in srgb, var(--fg) 6%, transparent); outline: none; }}
.no {{ flex: none; width: 18px; height: 18px; border-radius: 50%; border: 1.2px solid var(--fg); background: var(--bg); color: var(--fg); font-size: 10px; font-weight: 700; display: grid; place-items: center; margin-top: 1px; }}
.meta {{ color: var(--muted); font-size: 12px; }}
#tip {{ position: fixed; pointer-events: none; background: var(--bg); color: var(--fg); border: 1px solid var(--line); border-radius: 6px; padding: .55rem .7rem; max-width: 300px; font-size: 12.5px; box-shadow: 0 4px 16px rgba(0,0,0,.12); display: none; z-index: 2; }}
#tip b {{ display: block; margin-bottom: .2rem; }}
#tip .meta {{ display: block; }}
#tip ol {{ margin: .3rem 0 0; padding-left: 1.1rem; }}
.note {{ color: var(--muted); font-size: 12px; margin-top: 1rem; max-width: 70ch; }}
</style>
</head>
<body>
<main>
<h1>Digital Hermeneutics Handbook: chapter clusters</h1>
<p class="sub">{len(nodes)} chapters, {len(clusters)} clusters of {clusters[0]["size"]}, grouped by textual similarity. Hover a chapter or a cluster.</p>
<div class="fig">
<svg id="net" viewBox="{vb}" role="img" aria-label="Network of {len(nodes)} handbook chapters in {len(clusters)} clusters">
{chr(10).join(svg)}
</svg>
<ul id="legend">
{chr(10).join(legend)}
</ul>
</div>
<p class="note">{esc(note)}</p>
</main>
<div id="tip" role="tooltip"></div>
<script>
const D = {json.dumps(data, ensure_ascii=False)};
const svg = document.getElementById('net'), tip = document.getElementById('tip');
const nodes = [...svg.querySelectorAll('.node')], links = [...svg.querySelectorAll('.link')];
const islands = [...svg.querySelectorAll('.island, .badge')], items = [...document.querySelectorAll('#legend li')];
const esc = s => String(s).replace(/[&<>"]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}})[c]);
function clear() {{
  [...nodes, ...links, ...islands].forEach(e => e.classList.remove('dim', 'on'));
  tip.style.display = 'none';
}}
function showCluster(c) {{
  nodes.forEach(n => n.classList.toggle('dim', n.dataset.c !== String(c)));
  islands.forEach(e => e.classList.toggle('dim', e.dataset.c !== String(c)));
  links.forEach(l => {{
    const a = nodes[l.dataset.s].dataset.c, b = nodes[l.dataset.t].dataset.c;
    l.classList.toggle('dim', !(a === String(c) && b === String(c)));
  }});
}}
function showNode(i, ev) {{
  const nb = new Set([String(i)]);
  links.forEach(l => {{
    const on = l.dataset.s === String(i) || l.dataset.t === String(i);
    l.classList.toggle('on', on); l.classList.toggle('dim', !on);
    if (on) {{ nb.add(l.dataset.s); nb.add(l.dataset.t); }}
  }});
  nodes.forEach(n => n.classList.toggle('dim', !nb.has(n.dataset.i)));
  const n = D.nodes[i], c = D.clusters[n.cluster];
  tip.innerHTML = `<b>${{esc(n.title)}}</b><span class="meta">${{esc(n.authors)}}</span>` +
    `<span class="meta">Cluster ${{n.cluster + 1}}: ${{esc(c.terms.join(', '))}}</span>` +
    `<ol>${{n.related.map(([s, v]) => `<li>${{esc(s)}} <span class="meta" style="display:inline">${{v.toFixed(2)}}</span></li>`).join('')}}</ol>`;
  tip.style.display = 'block';
  const r = ev && ev.clientX != null ? {{x: ev.clientX, y: ev.clientY}} : (() => {{ const b = nodes[i].getBoundingClientRect(); return {{x: b.right, y: b.top}}; }})();
  const tw = tip.offsetWidth, th = tip.offsetHeight;
  tip.style.left = Math.min(r.x + 14, innerWidth - tw - 8) + 'px';
  tip.style.top = Math.min(r.y + 14, innerHeight - th - 8) + 'px';
}}
nodes.forEach((n, i) => {{
  n.addEventListener('mousemove', e => showNode(i, e));
  n.addEventListener('focus', () => showNode(i));
  n.addEventListener('mouseleave', clear); n.addEventListener('blur', clear);
}});
items.forEach(li => {{
  ['mouseenter', 'focus'].forEach(ev => li.addEventListener(ev, () => showCluster(li.dataset.c)));
  ['mouseleave', 'blur'].forEach(ev => li.addEventListener(ev, clear));
}});
</script>
</body>
</html>
"""
    open(a.out, "w").write(page)
    print(f"-> {a.out}")


if __name__ == "__main__":
    main()
