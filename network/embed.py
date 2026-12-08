"""Embed each chapter with gte-base-en-v1.5 (same model as the rodighiero site network).

Two vectors per chapter, both L2-normalised:
- chunked: the full text split into overlapping token windows, each embedded, then averaged;
- truncated: the text embedded in one pass, cut at the model's 8192-token window.

    python embed.py [--device cuda|mps|cpu] [--chunk 512] [--overlap 64]
"""
import argparse
import hashlib
import json
import os
import time

import numpy as np
from sentence_transformers import SentenceTransformer

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_NAME = "Alibaba-NLP/gte-base-en-v1.5"
MODEL_REVISION = "a829fd0e060bb84554da0dfd354d0de0f7712b7f"
MAX_SEQ_LENGTH = 8192


def chunks(tok, text, size, overlap):
    ids = tok(text, add_special_tokens=False)["input_ids"]
    step = size - overlap
    out = []
    for start in range(0, max(len(ids) - overlap, 1), step):
        out.append(tok.decode(ids[start:start + size]))
    return out, len(ids)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=os.path.join(HERE, "data", "chapters.jsonl"))
    ap.add_argument("--out", default=os.path.join(HERE, "results", "embeddings.npz"))
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--chunk", type=int, default=512)
    ap.add_argument("--overlap", type=int, default=64)
    ap.add_argument("--batch", type=int, default=32)
    a = ap.parse_args()

    recs = [json.loads(l) for l in open(a.data)]
    t0 = time.time()
    model = SentenceTransformer(MODEL_NAME, revision=MODEL_REVISION, device=a.device, trust_remote_code=True)
    tok = model.tokenizer
    print(f"model loaded on {a.device} in {time.time() - t0:.1f}s; {len(recs)} chapters")

    texts = [f"{r['title']}. {r['text']}" for r in recs]

    all_chunks, owner, ntok = [], [], []
    for i, t in enumerate(texts):
        cs, n = chunks(tok, t, a.chunk, a.overlap)
        all_chunks += cs
        owner += [i] * len(cs)
        ntok.append(n)
    owner = np.array(owner)
    model.max_seq_length = a.chunk + 16
    t1 = time.time()
    cv = model.encode(all_chunks, batch_size=a.batch, normalize_embeddings=True, show_progress_bar=False)
    chunked = np.stack([cv[owner == i].mean(0) for i in range(len(recs))])
    chunked /= np.linalg.norm(chunked, axis=1, keepdims=True)
    print(f"chunked: {len(all_chunks)} chunks in {time.time() - t1:.1f}s")

    model.max_seq_length = MAX_SEQ_LENGTH
    t2 = time.time()
    truncated = model.encode(texts, batch_size=1, normalize_embeddings=True, show_progress_bar=False)
    print(f"truncated: {len(texts)} texts in {time.time() - t2:.1f}s")

    for r, n, c in zip(recs, ntok, np.bincount(owner)):
        print(f"  {r['slug']:<18} {n:>6} tokens {c:>3} chunks {'(truncated)' if n > MAX_SEQ_LENGTH else ''}")

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    np.savez(a.out, slugs=np.array([r["slug"] for r in recs]), chunked=chunked.astype(np.float32),
             truncated=np.asarray(truncated, dtype=np.float32), tokens=np.array(ntok),
             hashes=np.array([hashlib.sha256(t.encode()).hexdigest() for t in texts]),
             model=MODEL_NAME, revision=MODEL_REVISION, chunk=a.chunk, overlap=a.overlap)
    print(f"saved {chunked.shape} -> {a.out}")


if __name__ == "__main__":
    main()
