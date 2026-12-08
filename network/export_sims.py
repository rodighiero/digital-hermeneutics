"""Export what the browser playground needs into public/ (committed; no chapter text):

- public/sims/<variant>.json: 32×32 cosine similarity (4 decimals, as build.py feeds the layout) (results/emb-*.npz);
- public/sims/index.json: the list of variants;
- public/chapters.json: per chapter slug, title, authors, apa, words and top TF-IDF keywords.

    python export_sims.py
"""
import glob
import json
import math
import os
from collections import Counter

import numpy as np

from build import tokens

HERE = os.path.dirname(os.path.abspath(__file__))
KEYWORDS = 15
MODEL_LABELS = {
    "gte-base-en-v1-5": "gte-base", "gte-large-en-v1-5": "gte-large",
    "nomic-embed-text-v1-5": "nomic", "bge-m3": "bge-m3",
}


def keywords(texts):
    docs = []
    for t in texts:
        tk = tokens(t)
        docs.append(Counter(tk) + Counter(f"{a} {b}" for a, b in zip(tk, tk[1:])))
    df = Counter(w for d in docs for w in d)
    n = len(docs)
    out = []
    for d in docs:
        total = sum(d.values()) or 1
        # min count 3 keeps one-off phrases out; df < n drops words every chapter uses
        ranked = sorted((w for w in d if d[w] >= 3 and df[w] < n), key=lambda w: d[w] / total * math.log(n / df[w]), reverse=True)
        picked = []
        for w in ranked:
            if any(w in p or p in w for p in picked):
                continue
            picked.append(w)
            if len(picked) == KEYWORDS:
                break
        out.append(picked)
    return out


def main():
    recs = [json.loads(l) for l in open(os.path.join(HERE, "data", "chapters.jsonl"))]
    order = [r["slug"] for r in recs]
    kws = keywords([f"{r['title']}. {r['text']}" for r in recs])
    os.makedirs(os.path.join(HERE, "public", "sims"), exist_ok=True)
    json.dump([{"slug": r["slug"], "title": r["title"], "authors": r["authors"], "apa": r["apa"],
                "words": r["words"], "keywords": k} for r, k in zip(recs, kws)],
              open(os.path.join(HERE, "public", "chapters.json"), "w"), ensure_ascii=False)

    variants = []
    for path in sorted(glob.glob(os.path.join(HERE, "results", "emb-*.npz"))):
        z = np.load(path)
        slugs = [str(s) for s in z["slugs"]]
        assert slugs == order, f"{path}: chapter order differs from data/chapters.jsonl"
        v = z["vectors"]
        sim = v @ v.T
        np.fill_diagonal(sim, 0)
        name = os.path.basename(path)[4:-4]                      # e.g. gte-base-en-v1-5-512
        model_key, chunk = name.rsplit("-", 1)
        off = sim[np.triu_indices(len(sim), 1)]
        variants.append({"id": name, "model": str(z["model"]), "label": MODEL_LABELS.get(model_key, model_key),
                         "chunk": chunk, "dim": int(v.shape[1]),
                         "min": round(float(off.min()), 3), "median": round(float(np.median(off)), 3),
                         "max": round(float(off.max()), 3)})
        json.dump(np.round(sim, 4).tolist(), open(os.path.join(HERE, "public", "sims", f"{name}.json"), "w"),
                  separators=(",", ":"))
        print(f"{name:<28} dim {v.shape[1]:>4}  sim {off.min():.3f}–{off.max():.3f} (median {np.median(off):.3f})")
    json.dump(variants, open(os.path.join(HERE, "public", "sims", "index.json"), "w"), indent=1)
    print(f"{len(variants)} variants, {len(recs)} chapters -> public/")


if __name__ == "__main__":
    main()
