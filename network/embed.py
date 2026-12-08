"""Embed each chapter with one model and one text mode; write one .npz per variant.

Text modes:
- --chunk N (N > 0): split the text into N-token windows (overlap N/8), embed each, average;
- --chunk 0: embed the whole text in one pass (every chapter fits the 8192-token window).

    python embed.py --model Alibaba-NLP/gte-base-en-v1.5 --chunk 512 [--device cuda]
    python embed.py --grid jobs/grid.txt --task $SLURM_ARRAY_TASK_ID   # one line of the grid
"""
import argparse
import hashlib
import json
import os
import re
import time

import numpy as np
from sentence_transformers import SentenceTransformer

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_SEQ_LENGTH = 8192
# Pinned revision for the model the site network uses; others use the latest.
REVISIONS = {"Alibaba-NLP/gte-base-en-v1.5": "a829fd0e060bb84554da0dfd354d0de0f7712b7f"}
# Models trained with a task prefix for documents.
PREFIXES = {"nomic-ai/nomic-embed-text-v1.5": "search_document: "}


def short(model):
    return re.sub(r"[^a-z0-9]+", "-", model.split("/")[-1].lower()).strip("-")


def chunk_texts(tok, text, size):
    overlap = size // 8
    ids = tok(text, add_special_tokens=False)["input_ids"]
    out = [tok.decode(ids[s:s + size]) for s in range(0, max(len(ids) - overlap, 1), size - overlap)]
    return out, len(ids)


def run(model_name, chunk, device, data, outdir, batch):
    recs = [json.loads(l) for l in open(data)]
    prefix = PREFIXES.get(model_name, "")
    texts = [f"{prefix}{r['title']}. {r['text']}" for r in recs]
    t0 = time.time()
    model = SentenceTransformer(model_name, revision=REVISIONS.get(model_name), device=device, trust_remote_code=True)
    tok = model.tokenizer
    print(f"{model_name} on {device}, loaded in {time.time() - t0:.1f}s")

    t1 = time.time()
    if chunk > 0:
        pieces, owner, ntok = [], [], []
        for i, t in enumerate(texts):
            cs, n = chunk_texts(tok, t, chunk)
            pieces += [prefix + c if prefix and not c.startswith(prefix) else c for c in cs]
            owner += [i] * len(cs)
            ntok.append(n)
        owner = np.array(owner)
        model.max_seq_length = chunk + 16
        cv = model.encode(pieces, batch_size=batch, normalize_embeddings=True, show_progress_bar=False)
        vec = np.stack([cv[owner == i].mean(0) for i in range(len(recs))])
        vec /= np.linalg.norm(vec, axis=1, keepdims=True)
        print(f"chunk {chunk}: {len(pieces)} pieces in {time.time() - t1:.1f}s")
    else:
        ntok = [len(tok(t, add_special_tokens=False)["input_ids"]) for t in texts]
        model.max_seq_length = MAX_SEQ_LENGTH
        vec = model.encode(texts, batch_size=1, normalize_embeddings=True, show_progress_bar=False)
        print(f"whole text: {len(texts)} texts in {time.time() - t1:.1f}s, max {max(ntok)} tokens"
              f"{' (some truncated)' if max(ntok) > MAX_SEQ_LENGTH else ''}")

    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, f"emb-{short(model_name)}-{chunk or 'whole'}.npz")
    np.savez(out, slugs=np.array([r["slug"] for r in recs]), vectors=np.asarray(vec, dtype=np.float32),
             tokens=np.array(ntok), model=model_name, chunk=chunk,
             hashes=np.array([hashlib.sha256(t.encode()).hexdigest() for t in texts]))
    print(f"saved {np.asarray(vec).shape} -> {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="Alibaba-NLP/gte-base-en-v1.5")
    ap.add_argument("--chunk", type=int, default=512, help="tokens per piece; 0 = whole text")
    ap.add_argument("--grid", help="file with one 'model chunk' pair per line")
    ap.add_argument("--task", type=int, help="line of --grid to run (0-based)")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--data", default=os.path.join(HERE, "data", "chapters.jsonl"))
    ap.add_argument("--outdir", default=os.path.join(HERE, "results"))
    ap.add_argument("--batch", type=int, default=32)
    a = ap.parse_args()
    if a.grid is not None:
        lines = [l.split() for l in open(a.grid) if l.strip() and not l.startswith("#")]
        a.model, chunk = lines[a.task]
        a.chunk = int(chunk)
    run(a.model, a.chunk, a.device, a.data, a.outdir, a.batch)


if __name__ == "__main__":
    main()
