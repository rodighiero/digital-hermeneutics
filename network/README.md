# network

Similarity network of the *Digital Hermeneutics Handbook* chapters, adapted from the publication network on dariorodighiero.com (`rodighiero/scripts/build-network.py` and `layout-network.js`).

One node per chapter. The chapters are first split into 8 groups of 4 or 5 (*balanced* rule; 33 chapters: seven of 4, one of 5): every chapter is in exactly one group, and the split maximises the similarity within groups (pairwise-swap search from 30 seeded starts). The links follow the groups: inside each group its maximum spanning tree on similarity (size − 1 links per group), and a dashed *bridge* from each group to the group it is most similar to on average, between the closest pair of chapters across the two. Each group is labelled with TF-IDF terms and its mean within-group similarity; the weakest group (0.59, against a corpus mean of 0.60) is a grouping of what is left rather than a theme.

## Pipeline

| Step | Where | Script | Output |
|---|---|---|---|
| 1. Extract text (title + body; no author line, headings, references, footnotes, tables) | local | `extract.py --docx <processed chapters>` | `data/chapters.jsonl` (git-ignored) |
| 2. Embed with gte-base-en-v1.5, full text in 512-token chunks | Hábrók, A100 | `jobs/embed.sh` → `embed.py` | `results/emb-*.npz` (git-ignored) |
| 3. Export similarity matrices and keywords | local | `export_sims.py` | `public/sims/*.json`, `public/chapters.json` |
| 4. Playground: groups, links and layout computed live | browser (Vite) | `index.html`, `src/main.js`, `src/engine.js` | |
| (canonical build) | local | `build.py` (`results/emb-gte-base-en-v1-5-512.npz`) → `layout.cjs` → `src/engine.js` | `network.json` |
| (figure) | local | `render.py` | `clusters.html`: standalone black-and-white figure (pebble per cluster, hover details) |

`src/engine.js` holds the balanced rule (groups and the links derived from them) and the d3-force layout (adapted from `rodighiero/scripts/layout-network.js`); the browser and `build.py` share it, and read the same 4-decimal similarity matrix (`build.similarity`). Layouts are seeded (seed 7 by default), so the same parameters always give the same picture. Group labels differ by design: the playground has no chapter text and votes over each chapter's keywords, while `network.json` and the figure use TF-IDF on the group's text.

## Playground

- **Groups**: number of balanced groups (2–16); the links follow from them.
- The setting lives in the URL, so a configuration can be bookmarked or shared.

## Commands

```sh
python extract.py --docx ~/GitHub/handbook-upload/out
hb connect                      # once per 8 h (MFA)
hb init                         # sync + build .venv on the cluster
hb submit jobs/embed.sh && hb wait && hb pull   # jobs/sweep.sh + grid.txt: optional multi-model sweep
python export_sims.py
npm install && npm run dev      # http://localhost:8000
python build.py                 # canonical network.json: --groups 8
python render.py                # clusters.html from network.json
```

Cluster settings are in `.hb` (syncs to `/scratch/p309268/dh-network`). Jobs request A100s explicitly: the default GPU pool also includes cards the current PyTorch wheels don't support. Models are cached in `/scratch/p309268/.cache/huggingface`.

The chapter texts are unpublished: `data/`, `results/` and `logs/` are git-ignored and never committed. `public/` holds only similarity numbers and per-chapter keywords; `network.json` holds titles, authors, word counts, positions and similarities.
