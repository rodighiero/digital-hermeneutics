# network

Similarity network of the *Digital Hermeneutics Handbook* chapters, adapted from the publication network on dariorodighiero.com (`rodighiero/scripts/build-network.py` and `layout-network.js`).

One node per chapter; a link joins two chapters that are among each other's 3 most similar (cosine ≥ the median 3rd-best similarity, 0.711 now); a chapter left without such a link gets a dashed link to its closest match. Clusters are connected components of ≥3 chapters, labelled with TF-IDF terms.

## Pipeline

| Step | Where | Script | Output |
|---|---|---|---|
| 1. Extract text (title + body; no author line, headings, references, footnotes, tables) | local | `extract.py --docx <processed chapters>` | `data/chapters.jsonl` (git-ignored) |
| 2. Embed with `Alibaba-NLP/gte-base-en-v1.5`, full text in 512-token chunks (64 overlap), averaged | Hábrók, A100 | `jobs/embed.sh` → `embed.py` | `results/embeddings.npz` (git-ignored) |
| 3. Similarity, links, d3-force layout, clusters | local (Python + Node) | `build.py` → `layout.js` | `network.json` |
| 4. View | Vite | `index.html`, `src/main.js`, `src/style.css` | `dist/` (git-ignored) |

## Commands

```sh
python extract.py --docx ~/GitHub/handbook-upload/out
hb connect                      # once per 8 h (MFA)
hb init                         # first time: sync + build .venv on the cluster
hb submit jobs/embed.sh && hb wait && hb pull
python build.py                 # options: --vectors chunked|truncated --k 3 --strong 0.71 --fallback 0.62
npm install                     # first time
npm run dev                     # http://localhost:5173, reloads when build.py rewrites network.json
npm run build                   # static site in dist/
```

Cluster settings are in `.hb` (syncs to `/scratch/p309268/dh-network`). The job requests an A100 explicitly: the default GPU pool also includes cards the current PyTorch wheels don't support.

The chapter texts are unpublished: `data/`, `results/` and `logs/` are git-ignored and never committed. `network.json` holds titles, authors, word counts, positions and similarities only.
