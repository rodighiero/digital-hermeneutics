"""Build network.json from the chapter embeddings: similarity, links, layout, clusters.

Adapted from rodighiero/scripts/build-network.py. Links and layout come from layout.cjs
(mutual k-nearest neighbours + fallback, d3-force). Because chapters of one book are
closer to each other than separate papers, the thresholds default to values read off
this corpus's own similarity distribution instead of the site's fixed 0.65 / 0.60.

    python build.py [--clusters balanced --groups 8]
    python build.py --clusters components|linkage [--strong 0.xx] [--fallback 0.xx] [--k 3]

The default (balanced) splits the chapters into --groups groups of equal size (±1) that
maximise within-group similarity, and derives the links from them: each group's maximum
spanning tree, plus one bridge from each group to its most similar group.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CLUSTER_TERMS = 3
RELATED_K = 3
_WORD_RE = re.compile(r"[a-zàâäçéèêëîïôöùûüÿœ']{4,}")
# English filler plus words every chapter of this book uses, so that TF-IDF
# surfaces what distinguishes a cluster rather than what the handbook is about.
_STOP = set(
    """a an and or of to in for on with as by from is are be was were this that these those
    we our us using use used it its their they them can more most into at than not only also
    such other about between within across over under out up off two one three first second
    new each any all how what when where which who whom whose why while there here
    have has had been being does doing would could should might must will shall very much
    many some what even rather thus therefore however because since through upon whether
    itself themselves both same different way ways form forms part terms sense kind
    chapter section paper article argue argues approach study research work works case
    make making made give given show shown see seen take taken become becomes
    digital hermeneutics hermeneutic hermeneutical interpretation interpretive interpretative
    understanding meaning""".split()
)


def tokens(text):
    return [w for w in _WORD_RE.findall(text.lower()) if w not in _STOP]


def terms_for(groups, texts):
    """TF-IDF (unigrams + bigrams) of each group's text against the whole corpus."""
    docs = []
    for t in texts:
        tk = tokens(t)
        docs.append(Counter(tk) + Counter(f"{a} {b}" for a, b in zip(tk, tk[1:])))
    df = Counter(w for d in docs for w in d)
    n = len(docs)
    out = []
    for g in groups:
        tf = Counter()
        for i in g:
            tf.update(docs[i])
        total = sum(tf.values()) or 1
        # a term must appear in most of the group's chapters to label it
        def score(w):
            members = sum(1 for i in g if w in docs[i])
            if members < max(2, math.ceil(len(g) * 0.5)):
                return 0
            return tf[w] / total * math.log(n / df[w])
        ranked = sorted(tf, key=score, reverse=True)
        picked = []
        for w in ranked:
            if score(w) <= 0 or len(picked) == CLUSTER_TERMS:
                break
            if any(w in p or p in w for p in picked):
                continue
            picked.append(w)
        out.append(picked)
    return out


def components(n, links):
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for l in links:
        parent[find(l["source"])] = find(l["target"])
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return sorted(groups.values(), key=len, reverse=True)


def linkage_groups(sim, max_size, min_sim):
    """Average-linkage agglomerative clustering on cosine similarity, capped at max_size.

    Repeatedly merges the two most similar groups (mean pairwise similarity) whose
    combined size stays within max_size, until no allowed merge reaches min_sim.
    """
    groups = [[i] for i in range(len(sim))]
    while True:
        best = None
        for x in range(len(groups)):
            for y in range(x + 1, len(groups)):
                if len(groups[x]) + len(groups[y]) > max_size:
                    continue
                d = float(np.mean([sim[i, j] for i in groups[x] for j in groups[y]]))
                if best is None or d > best[0]:
                    best = (d, x, y)
        if best is None or best[0] < min_sim:
            break
        _, x, y = best
        groups[x] = groups[x] + groups[y]
        del groups[y]
    return sorted(groups, key=lambda g: (-len(g), g[0]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=os.path.join(HERE, "data", "chapters.jsonl"))
    ap.add_argument("--emb", default=os.path.join(HERE, "results", "embeddings.npz"))
    ap.add_argument("--out", default=os.path.join(HERE, "network.json"))
    ap.add_argument("--vectors", choices=("chunked", "truncated"), default="chunked")
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--clusters", choices=("balanced", "linkage", "components"), default="balanced",
                    help="balanced: equal-size groups, links from groups; linkage: small groups by "
                         "similarity; components: groups of solid links (site rule)")
    ap.add_argument("--groups", type=int, default=8, help="number of groups (balanced)")
    ap.add_argument("--max-size", type=int, default=3, help="largest group (linkage)")
    ap.add_argument("--cluster-sim", type=float, default=0.70, help="min mean similarity within a group (linkage)")
    ap.add_argument("--min-size", type=int, default=3, help="smallest group shown as a cluster")
    ap.add_argument("--strong", type=float, help="min similarity for a mutual link (default: median 2nd-best)")
    ap.add_argument("--fallback", type=float, help="min similarity for a fallback link (default: min best)")
    a = ap.parse_args()

    recs = {json.loads(l)["slug"]: json.loads(l) for l in open(a.data)}
    z = np.load(a.emb)
    slugs = [str(s) for s in z["slugs"]]
    vec = z[a.vectors]
    recs = [recs[s] for s in slugs]
    n = len(slugs)

    sim = vec @ vec.T
    np.fill_diagonal(sim, 0)
    srt = np.sort(sim, axis=1)[:, ::-1]
    off = sim[np.triu_indices(n, 1)]
    strong = a.strong if a.strong is not None else round(float(np.median(srt[:, a.k - 1])), 3)
    fallback = a.fallback if a.fallback is not None else round(float(srt[:, 0].min()) - 0.001, 3)
    print(f"{n} chapters, {a.vectors} vectors ({z['model']})")
    print(f"pairwise sim: min {off.min():.3f}  median {np.median(off):.3f}  max {off.max():.3f}")
    print(f"best-match sim: min {srt[:, 0].min():.3f}  median {np.median(srt[:, 0]):.3f}  max {srt[:, 0].max():.3f}")
    if a.clusters != "balanced":
        print(f"thresholds: mutual k={a.k}, strong {strong}, fallback {fallback}")

    if a.clusters == "linkage":
        groups = [g for g in linkage_groups(sim, a.max_size, a.cluster_sim) if len(g) >= a.min_size]
    payload = {
        "groups": groups if a.clusters == "linkage" else [],
        "nodes": [{"slug": s} for s in slugs],
        "similarity": [[round(float(x), 4) for x in row] for row in sim],
        "params": {"strong_sim": strong, "fallback_sim": fallback, "mutual_k": a.k,
                   **({"rule": "balanced", "groups": a.groups} if a.clusters == "balanced" else {})},
    }
    proc = subprocess.run(["node", os.path.join(HERE, "layout.cjs")], input=json.dumps(payload),
                          capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise SystemExit("layout.cjs failed (is Node installed?)")
    lay = json.loads(proc.stdout)
    links = lay["links"]

    if a.clusters == "components":
        groups = [g for g in components(n, [l for l in links if not l.get("fb")]) if len(g) >= a.min_size]
    elif a.clusters == "balanced":
        groups = [g["members"] for g in lay["groups"]]
    texts = [f"{r['title']}. {r['text']}" for r in recs]
    terms = terms_for(groups, texts)
    cluster_of = {}
    clusters = []
    for cid, (g, t) in enumerate(zip(groups, terms)):
        for i in g:
            cluster_of[i] = cid
        clusters.append({"id": cid, "label": t[0] if t else f"cluster {cid}", "terms": t,
                         "slugs": [slugs[i] for i in g], "size": len(g),
                         "cohesion": round(float(np.mean([sim[i, j] for i in g for j in g if i < j])), 4)})

    nodes = []
    for i, r in enumerate(recs):
        rel = np.argsort(-sim[i])[:RELATED_K]
        nodes.append({
            "slug": slugs[i], "title": r["title"], "authors": r["authors"], "apa": r["apa"],
            "words": r["words"], "x": lay["positions"][i][0], "y": lay["positions"][i][1],
            "cluster": cluster_of.get(i),
            "related": [{"slug": slugs[j], "sim": round(float(sim[i, j]), 4)} for j in rel],
        })

    extra = ({"groups": a.groups} if a.clusters == "balanced"
             else {"max_size": a.max_size, "cluster_sim": a.cluster_sim})
    out = {"canvas": lay["canvas"], "params": {**lay["params"], "vectors": a.vectors,
           "clusters": a.clusters, **extra,
           "model": str(z["model"]), "chunk": int(z["chunk"])},
           "nodes": nodes, "links": links, "clusters": clusters}
    json.dump(out, open(a.out, "w"), ensure_ascii=False, indent=1)

    deg = Counter()
    for l in links:
        deg[l["source"]] += 1
        deg[l["target"]] += 1
    print(f"links: {len(links)} ({sum(1 for l in links if l.get('fb'))} fallback, "
          f"{sum(1 for l in links if l.get('bridge'))} between groups); "
          f"isolated: {[slugs[i] for i in range(n) if not deg[i]]}")
    print(f"layout: {lay['attempts']} attempts, {lay['crossings']} crossings, clearance {lay['clearance']}")
    for c in clusters:
        print(f"  cluster {c['id']} ({c['size']}, sim {c['cohesion']:.3f}): {', '.join(c['terms'])} — {', '.join(c['slugs'])}")
    print(f"-> {a.out}")


if __name__ == "__main__":
    main()
