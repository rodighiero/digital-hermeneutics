# chapter-conversion

Scripts used to turn the chapter manuscripts of the *Digital Hermeneutics Handbook* into clean, uniformly formatted drafts for the contributors (uploaded to Google Drive as Google Docs).

Everything happens on the `.docx` before upload; the text itself is never rewritten.

## What it does

`docx_layout.py` — per chapter:
- removes comments (anchors, references, comment parts), highlights, shading and coloured text (links keep their colour);
- removes page breaks and empty paragraphs (also inside content controls);
- removes listed metadata lines (affiliations, e-mails, version notes) and inserts a single author line above the title;
- applies the house layout: Garamond throughout; title 18 bold centred; subtitle 14 italic; H1 14 bold, H2 13 bold, H3 12 bold italic (left, keep-with-next); body 12, justified, 1.5 spacing, 8 pt after; block quotes indented 0.5"; references single-spaced with 0.5" hanging indent; footnotes, headers and page numbers 10 pt.

`accept_changes.py` — accepts all tracked changes (insertions, deletions, moves, formatting changes) and turns off change tracking.

`batch.py` — runs `docx_layout` over every chapter in `chapters.json` and prints one JSON line per chapter (file name in the form `APA authors – Title`, SHA-256, short report).

`candidates.py` — lists title/heading candidates with the paragraph indices used in `chapters.json`.

`verify.py` — summarises a Google Docs API `documents.get` JSON (styles, fonts, empty paragraphs, page breaks, footnotes, headings) to check the uploaded result.

## chapters.json

One entry per chapter: `src` (file name), `apa` (authors for the file name), `authors` (author line), optional `name` (title override), and `spec`:

| key | meaning |
|---|---|
| `title` | index of the title paragraph |
| `sub` | indices of subtitle paragraphs |
| `h1` / `h2` / `h3` | indices of headings by level |
| `refs` | index of the references heading (styled H1; following paragraphs styled as references) |
| `refs_from` | index where references start when there is no heading |
| `remove` | indices of paragraphs to delete |

Indices count the top-level body paragraphs that contain text, in original order (see `candidates.py`).

## Usage

```sh
cd chapter-conversion
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python candidates.py src/Chapter.docx              # find indices for chapters.json
.venv/bin/python accept_changes.py in.docx src/Chapter.docx  # only if the file has tracked changes
.venv/bin/python batch.py --src src --out out > out/batch.jsonl
```

PDF manuscripts were first converted to Google Docs by Drive (OCR), exported as `.docx`, then processed the same way.
