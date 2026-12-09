"""Chapter keywords and cluster titles from an open LLM, run on Hábrók (jobs/label.sh).

The chapter texts are unpublished, so the model runs on the cluster: Qwen2.5-32B-Instruct
(Apache-2.0, 32k context, so every full chapter fits in one prompt; two A100s), pinned revision,
greedy decoding so a rerun gives the same labels.

1. Keywords: per chapter, title + full text -> three concepts (no person names).
2. Titles: per distinct group of the playground's options (public/layouts.json, 8-12
   groups), each member's title and keywords -> a short title for the group.

Output: results/labels.json, in the format the playground and render.py read from
public/labels.json ({"keywords": {slug: [3]}, "titles": [{"members": [slugs], "title"}]}).

    python label.py [--dry-run]     # --dry-run prints the first prompt of each stage
"""
import argparse
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = "Qwen/Qwen2.5-32B-Instruct"
REVISION = "5ede1c97bbab6ce5cda5812749b4c0bdf79b18dd"
# Generic words a label must not lean on: every chapter is about digital interpretation.
GENERIC = re.compile(r"\b(hermeneutic\w*|interpret\w*|digital)\b", re.I)
ACRONYMS = {w.lower(): w for w in ["AI", "GenAI", "XAI", "OAIS", "STS", "LLM", "LLMs", "ANN", "ANNs", "TV", "DH"]}

KEYWORDS_PROMPT = """Below is a chapter from an academic handbook on digital hermeneutics.

Give the three keywords that best describe what this chapter is about.
- First keyword: the chapter's main object of study (what it examines: a practice, medium, technology or case).
- Second and third: the key concepts it uses or proposes.
- Concrete and specific to this chapter; a reader should be able to tell it apart from the other chapters by them.
- Not names of people or authors.
- One to three words each, lower case except proper nouns and acronyms (write "AI", not "ai").
- Do not use "hermeneutics", "hermeneutic", "interpretation", "interpretive" or "digital": every chapter of the handbook is about digital interpretation.

Example for a chapter on how archivists select records: {{"keywords": ["archival appraisal", "technical mediation", "post-digital memory"]}}

Answer only with JSON: {{"keywords": ["...", "...", "..."]}}

Title: {title}

{text}"""

TITLE_PROMPT = """These chapters of an academic handbook on digital hermeneutics were grouped together because their texts are similar.

{members}

Write a title for the group: at most six words, naming the concrete topic the chapters share.
- Sentence case: only the first word and proper nouns or acronyms capitalised.
- If they share little, name two or three of their concrete topics side by side.
- Do not use "hermeneutics", "hermeneutic", "interpretation", "interpretive" or "digital": every chapter of the handbook is about digital interpretation.
- No vague titles ("Approaches in digital contexts") and no lists of adjectives ("Computational, audiovisual, algorithmic").

Good titles: "Archives, preservation and memory", "AI and its controversies", "Data visualization as care", "Memes, refusal and AI imaginaries".

Answer only with JSON: {{"title": "..."}}"""


def load():
    texts = [json.loads(l) for l in open(os.path.join(HERE, "data", "chapters.jsonl"))]
    chapters = json.load(open(os.path.join(HERE, "public", "chapters.json")))
    assert [c["slug"] for c in chapters] == [t["slug"] for t in texts], "chapters.json and chapters.jsonl differ; rerun export_sims.py"
    layouts = json.load(open(os.path.join(HERE, "public", "layouts.json")))
    groups, seen = [], set()
    for k in sorted(layouts, key=int):
        for g in layouts[k]["groups"]:
            members = sorted(chapters[i]["slug"] for i in g["members"])
            if tuple(members) not in seen:
                seen.add(tuple(members))
                groups.append(members)
    return texts, chapters, groups


def parse(answer, check):
    m = re.search(r"\{.*\}", answer, re.S)
    if not m:
        raise ValueError("no JSON object in the answer")
    out = json.loads(m.group(0))
    check(out)
    return out


def fix_case(text, sentence):
    """Acronyms in capitals; with `sentence`, everything else lower case after the first
    word (the model tends to answer in Title Case whatever it is told)."""
    words = text.strip().split(" ")
    out = []
    for i, w in enumerate(words):
        core = re.sub(r"\W", "", w).lower()
        if core in ACRONYMS:
            w = w.lower().replace(core, ACRONYMS[core])
        elif sentence and i > 0 and not (len(core) > 1 and w.isupper()):
            w = w.lower()
        out.append(w)
    if sentence and out:
        out[0] = out[0][:1].upper() + out[0][1:]
    return " ".join(out)


def check_keywords(o):
    kw = o.get("keywords")
    if not (isinstance(kw, list) and len(kw) == 3 and all(isinstance(w, str) and w.strip() for w in kw)):
        raise ValueError('"keywords" must be a list of three non-empty strings')
    bad = [w for w in kw if GENERIC.search(w)]
    if bad:
        raise ValueError(f"generic keyword(s) {bad}; give more specific ones")


def check_title(o):
    t = o.get("title")
    if not (isinstance(t, str) and t.strip() and len(t.split()) <= 8):
        raise ValueError('"title" must be a non-empty string of at most eight words')
    if GENERIC.search(t):
        raise ValueError("the title uses a generic word (hermeneutics, interpretation, digital); be more specific")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "results", "labels.json"))
    a = ap.parse_args()
    texts, chapters, groups = load()
    print(f"{len(texts)} chapters, {len(groups)} groups")

    if a.dry_run:
        t = texts[0]
        print(KEYWORDS_PROMPT.format(title=t["title"], text=t["text"])[:1500], "\n[...]\n")
        title_of = {c["slug"]: c["title"] for c in chapters}
        print(TITLE_PROMPT.format(members="\n".join(f"- {title_of[s]} (keywords: ...)" for s in groups[0])))
        return

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
    model = AutoModelForCausalLM.from_pretrained(MODEL, revision=REVISION, torch_dtype=torch.bfloat16, device_map="auto")
    model.eval()

    def ask(prompt, check):
        messages = [{"role": "user", "content": prompt}]
        answer, last = "", None
        for attempt in range(2):
            ids = tok.apply_chat_template(messages, add_generation_prompt=True, return_tensors="pt").to(model.device)
            with torch.no_grad():
                gen = model.generate(ids, max_new_tokens=80, do_sample=False, temperature=None, top_p=None, top_k=None)
            answer = tok.decode(gen[0, ids.shape[1]:], skip_special_tokens=True).strip()
            try:
                return parse(answer, check)
            except (ValueError, json.JSONDecodeError) as e:
                if "generic" in str(e):
                    last = json.loads(re.search(r"\{.*\}", answer, re.S).group(0))
                print(f"  retry ({e}): {answer!r}")
                messages += [{"role": "assistant", "content": answer},
                             {"role": "user", "content": f"That answer is invalid: {e}. Answer only with the JSON."}]
        if last is not None:
            print(f"  kept despite generic word: {answer!r}")
            return last
        raise SystemExit(f"no valid answer after retry: {answer!r}")

    keywords = {}
    for t in texts:
        kw = [fix_case(w, False) for w in ask(KEYWORDS_PROMPT.format(title=t["title"], text=t["text"]), check_keywords)["keywords"]]
        keywords[t["slug"]] = kw
        print(f"{t['slug']}: {', '.join(kw)}", flush=True)

    title_of = {c["slug"]: c["title"] for c in chapters}
    titles = []
    for g in groups:
        members = "\n".join(f"- {title_of[s]} (keywords: {', '.join(keywords[s])})" for s in g)
        t = ask(TITLE_PROMPT.format(members=members), check_title)["title"].strip().rstrip(".")
        t = fix_case(t, True)
        titles.append({"members": g, "title": t})
        print(f"{' / '.join(g)}: {t}", flush=True)

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump({"model": MODEL, "revision": REVISION, "keywords": keywords, "titles": titles},
              open(a.out, "w"), ensure_ascii=False, indent=1)
    print(f"-> {a.out}")


if __name__ == "__main__":
    main()
