"""Build network.json from the chapter embeddings: similarity, groups, links, layout.

Adapted from rodighiero/scripts/build-network.py. Groups, links and layout come from
layout.cjs (src/engine.js, d3-force). The chapters are split into --groups groups of
equal size (±1) that maximise within-group similarity, and the links are derived from
them: each group's maximum spanning tree, plus one bridge from each group to its most
similar group.

    python build.py [--groups 11]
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


def bags(texts):
    """Unigram + bigram counts per text, and the document frequency of each term."""
    docs = []
    for t in texts:
        tk = tokens(t)
        docs.append(Counter(tk) + Counter(f"{a} {b}" for a, b in zip(tk, tk[1:])))
    return docs, Counter(w for d in docs for w in d)


def distinct(ranked, k):
    """The first k terms of `ranked`, skipping any that contains or is contained in one already kept."""
    picked = []
    for w in ranked:
        if len(picked) == k:
            break
        if not any(w in p or p in w for p in picked):
            picked.append(w)
    return picked


def similarity(vectors):
    """Cosine similarity of unit vectors, zero diagonal, 4 decimals (what the browser gets too)."""
    sim = vectors.astype(np.float64) @ vectors.T.astype(np.float64)
    np.fill_diagonal(sim, 0)
    return np.round(sim, 4)


def terms_for(groups, texts):
    """TF-IDF (unigrams + bigrams) of each group's text against the whole corpus."""
    docs, df = bags(texts)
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
        out.append(distinct(sorted((w for w in tf if score(w) > 0), key=score, reverse=True), CLUSTER_TERMS))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=os.path.join(HERE, "data", "chapters.jsonl"))
    ap.add_argument("--emb", default=os.path.join(HERE, "results", "emb-gte-base-en-v1-5-512.npz"))
    ap.add_argument("--out", default=os.path.join(HERE, "network.json"))
    ap.add_argument("--groups", type=int, default=11, help="number of groups")
    a = ap.parse_args()

    recs = {r["slug"]: r for r in map(json.loads, open(a.data))}
    z = np.load(a.emb)
    slugs = [str(s) for s in z["slugs"]]
    recs = [recs[s] for s in slugs]
    n = len(slugs)

    sim = similarity(z["vectors"])
    off = sim[np.triu_indices(n, 1)]
    best = sim.max(axis=1)
    median = round(float(np.median(off)), 4)
    print(f"{n} chapters ({z['model']}, {int(z['chunk'])}-token chunks)")
    print(f"pairwise sim: min {off.min():.3f}  median {median:.3f}  max {off.max():.3f}")
    print(f"best-match sim: min {best.min():.3f}  median {np.median(best):.3f}  max {best.max():.3f}")

    payload = {"similarity": sim.tolist(), "params": {"groups": a.groups}}
    proc = subprocess.run(["node", os.path.join(HERE, "layout.cjs")], input=json.dumps(payload),
                          capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise SystemExit("layout.cjs failed (is Node installed?)")
    lay = json.loads(proc.stdout)
    links = lay["links"]

    groups = [g["members"] for g in lay["groups"]]
    terms = terms_for(groups, [f"{r['title']}. {r['text']}" for r in recs])
    cluster_of = {}
    clusters = []
    for cid, (g, t) in enumerate(zip(lay["groups"], terms)):
        for i in g["members"]:
            cluster_of[i] = cid
        clusters.append({"id": cid, "label": t[0] if t else f"cluster {cid}", "terms": t,
                         "slugs": [slugs[i] for i in g["members"]], "size": len(g["members"]),
                         "cohesion": round(g["cohesion"], 4)})

    nodes = []
    for i, r in enumerate(recs):
        rel = np.argsort(-sim[i])[:RELATED_K]
        nodes.append({
            "slug": slugs[i], "title": r["title"], "authors": r["authors"], "apa": r["apa"],
            "words": r["words"], "x": lay["positions"][i][0], "y": lay["positions"][i][1],
            "cluster": cluster_of[i],
            "related": [{"slug": slugs[j], "sim": float(sim[i, j])} for j in rel],
        })

    out = {"canvas": lay["canvas"], "params": {**lay["params"], "median_sim": median,
           "model": str(z["model"]), "chunk": int(z["chunk"])},
           "nodes": nodes, "links": links, "clusters": clusters}
    json.dump(out, open(a.out, "w"), ensure_ascii=False, indent=1)

    print(f"links: {len(links)} ({sum(1 for l in links if l.get('bridge'))} between groups)")
    print(f"layout: {lay['attempts']} attempts, {lay['crossings']} crossings, clearance {lay['clearance']}")
    for c in clusters:
        print(f"  cluster {c['id']} ({c['size']}, sim {c['cohesion']:.3f}): {', '.join(c['terms'])} — {', '.join(c['slugs'])}")
    print(f"-> {a.out}")


if __name__ == "__main__":
    main()
