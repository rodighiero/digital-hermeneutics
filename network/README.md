# network

Similarity network of the *Digital Hermeneutics Handbook* chapters, adapted from the publication network on dariorodighiero.com (`rodighiero/scripts/build-network.py` and `layout-network.js`).

One node per chapter. The chapters are first split into 8 groups of 4 (*balanced* rule): every chapter is in exactly one group, and the split maximises the similarity within groups (pairwise-swap search from 30 seeded starts). The links follow the groups: inside each group its maximum spanning tree on similarity (3 links per group), and a dashed *bridge* from each group to the group it is most similar to on average, between the closest pair of chapters across the two. Each group is labelled with TF-IDF terms and its mean within-group similarity; the two weakest groups (≈ 0.58–0.59, against a corpus mean of 0.60) are groupings of what is left rather than themes.

`--clusters components` restores the site's rule (mutual 3-nearest-neighbour links above 0.711, dashed fallback to the closest match, groups = connected solid links); `--clusters linkage` gives small average-linkage groups.

## Pipeline

| Step | Where | Script | Output |
|---|---|---|---|
| 1. Extract text (title + body; no author line, headings, references, footnotes, tables) | local | `extract.py --docx <processed chapters>` | `data/chapters.jsonl` (git-ignored) |
| 2. Embed with gte-base-en-v1.5, full text in 512-token chunks | Hábrók, A100 | `jobs/embed.sh` → `embed.py` | `results/emb-*.npz` (git-ignored) |
| 3. Export similarity matrices and keywords | local | `export_sims.py` | `public/sims/*.json`, `public/chapters.json` |
| 4. Playground: links, groups and layout computed live | browser (Vite) | `index.html`, `src/main.js`, `src/engine.js` | |
| (canonical build) | local | `build.py` → `layout.cjs` → `src/engine.js` | `network.json` |
| (figure) | local | `render.py` | `clusters.html`: standalone black-and-white figure (pebble per cluster, hover details) |

`src/engine.js` holds the balanced rule (groups and the links derived from them), the mutual-kNN link rule with its fallback, the other group rules and the d3-force layout (adapted from `rodighiero/scripts/layout-network.js`); the browser and `build.py` share it. Layouts are seeded, so the same parameters always give the same picture.

## Playground

- **Groups**: *balanced* (number of groups; links derived from the groups), *linked* (connected by solid links) or *similar* (average-linkage, capped size and mean similarity); minimum size.
- **Links** (linked and similar only): k, strong threshold, fallback on/off and threshold.
- **Matrix** (linked and similar only): k (rows 1–8) × strong (columns 0.55–0.85); shade = chapters without links, number of groups, largest group or links. Click a cell to use it.
- The settings live in the URL, so a configuration can be bookmarked or shared.

## Commands

```sh
python extract.py --docx ~/GitHub/handbook-upload/out
hb connect                      # once per 8 h (MFA)
hb init                         # sync + build .venv on the cluster
hb submit jobs/embed.sh && hb wait && hb pull   # jobs/sweep.sh + grid.txt: optional multi-model sweep
python export_sims.py
npm install && npm run dev      # http://localhost:8000
python build.py                 # canonical network.json: --clusters balanced --groups 8
python build.py --clusters components --k 3 --strong 0.711 --fallback 0.62   # previous rule
python render.py                # clusters.html from network.json
```

Cluster settings are in `.hb` (syncs to `/scratch/p309268/dh-network`). Jobs request A100s explicitly: the default GPU pool also includes cards the current PyTorch wheels don't support. Models are cached in `/scratch/p309268/.cache/huggingface`.

The chapter texts are unpublished: `data/`, `results/` and `logs/` are git-ignored and never committed. `public/` holds only similarity numbers and per-chapter keywords; `network.json` holds titles, authors, word counts, positions and similarities.
