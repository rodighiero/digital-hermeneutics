# network

Similarity network of the *Digital Hermeneutics Handbook* chapters, adapted from the publication network on dariorodighiero.com (`rodighiero/scripts/build-network.py` and `layout-network.js`).

One node per chapter; a link joins two chapters that are among each other's 3 most similar (cosine ≥ the median 3rd-best similarity, 0.711 now); a chapter left without such a link gets a dashed link to its closest match. Clusters are small groups (at most 3 chapters, mean similarity ≥ 0.70) formed by average-linkage clustering on the similarities; the layout pulls each group together, and each is labelled with TF-IDF terms. `--clusters components` restores the site's rule (connected groups of solid links).

## Pipeline

| Step | Where | Script | Output |
|---|---|---|---|
| 1. Extract text (title + body; no author line, headings, references, footnotes, tables) | local | `extract.py --docx <processed chapters>` | `data/chapters.jsonl` (git-ignored) |
| 2. Embedding sweep: 4 models × 4 text modes (`jobs/grid.txt`) | Hábrók, A100 job array | `jobs/sweep.sh` → `embed.py` | `results/emb-*.npz` (git-ignored) |
| 3. Export similarity matrices and keywords | local | `export_sims.py` | `public/sims/*.json`, `public/chapters.json` |
| 4. Playground: links, groups and layout computed live | browser (Vite) | `index.html`, `src/main.js`, `src/engine.js` | |
| (canonical build) | local | `build.py` → `layout.cjs` → `src/engine.js` | `network.json` |

`src/engine.js` holds the link rule (mutual k-nearest neighbours above *strong*, plus a nearest-neighbour fallback), both group rules and the d3-force layout (adapted from `rodighiero/scripts/layout-network.js`); the browser and `build.py` share it. Layouts are seeded, so the same parameters always give the same picture.

## Playground

- **Embedding**: model (gte-base, gte-large, nomic, bge-m3) and text mode (256/512/1024-token chunks averaged, or the whole text).
- **Links**: k, strong threshold, fallback on/off and threshold.
- **Groups**: *linked* (connected by solid links) or *similar* (average-linkage, capped size and mean similarity); minimum size.
- **Matrix**: k (rows 1–8) × strong (columns 0.55–0.85); shade = chapters without links, number of groups, largest group or links. Click a cell to use it.
- The settings live in the URL, so a configuration can be bookmarked or shared.

## Commands

```sh
python extract.py --docx ~/GitHub/handbook-upload/out
hb connect                      # once per 8 h (MFA)
hb init                         # sync + build .venv on the cluster
hb submit jobs/sweep.sh && hb wait && hb pull
python export_sims.py
npm install && npm run dev      # http://localhost:8000
python build.py                 # canonical network.json: --k 3 --strong 0.711 --fallback 0.62 --clusters components|linkage
```

Cluster settings are in `.hb` (syncs to `/scratch/p309268/dh-network`). Jobs request A100s explicitly: the default GPU pool also includes cards the current PyTorch wheels don't support. Models are cached in `/scratch/p309268/.cache/huggingface`.

The chapter texts are unpublished: `data/`, `results/` and `logs/` are git-ignored and never committed. `public/` holds only similarity numbers and per-chapter keywords; `network.json` holds titles, authors, word counts, positions and similarities.
