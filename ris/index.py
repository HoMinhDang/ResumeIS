"""Extracted JSON + page texts -> chunks with vectors, and a table of all candidates.

The JSON is the main source: every entry (one job, one project, ...) becomes one chunk. The page
text has two other jobs. It gives each value its page and original lines, for citations. And
lines that the JSON has no field for, such as a summary or volunteer work, become chunks of their
own. A resume whose extraction failed is therefore still indexed, from its page text alone.
"""
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np
from jsonschema import Draft202012Validator

from . import llm
from .config import STORE
from .embed import MODEL, ModelError, Vectors, embed, similarity
from .extract import MANIFEST, extract_one, load_schema, write_json
from .read import cached_pages, find_resumes, read_pages

INDEX = STORE / "index"
NEAR = 10  # lines; values of one entry that are farther apart do not belong together
MAX_GAP = 2  # lines between two lines of an entry that are taken as part of it, such as a job's city
MIN_WORDS = 8  # smaller groups of leftover lines share one chunk per page
MAX_WORDS = 150  # longer groups of leftover lines are split
RRF = 60  # the usual constant of reciprocal rank fusion; a larger one makes the top ranks count less

HEADING_WORDS = set(
    "about and awards background career certificates certifications contact core courses credentials details"
    " education employment experience expertise history info key languages licenses me personal professional profile"
    " projects qualifications selected skills studies summary technical tools training work".split()
)


class PageText:
    """The lines of a resume, searchable without regard to case, accents, spaces and punctuation."""

    def __init__(self, pages):
        self.lines = [(n, line.strip()) for n, page in enumerate(pages, 1) for line in page.split("\n") if line.strip()]
        self.flat, self.line_of, self.joined = "", [], []  # joined: no separator before this character
        for number, (_, line) in enumerate(self.lines):
            flat, joined = _flatten(line)
            self.flat += flat
            self.joined += joined
            self.line_of += [number] * len(flat)
        self.used = np.zeros(len(self.flat), bool)  # characters that some JSON value accounts for
        self.owned = set()  # lines that belong to a chunk

    def find(self, value):
        """Every place of `value`. A place is a list of (start, end) ranges in `flat`."""
        target = _flatten(value)[0]
        words = [w for w in (_flatten(word)[0] for word in value.split()) if w]
        return self._exact(target) + self._scattered(words)

    def _exact(self, target, start=0, end=None):
        whole, inside = [], []
        at = self.flat.find(target, start, end) if target else -1
        while at >= 0:
            stop = at + len(target)
            is_word = not self.joined[at] and (stop == len(self.flat) or not self.joined[stop])
            (whole if is_word else inside).append([(at, stop)])
            at = self.flat.find(target, at + 1, end)
        # OCR can glue two words together, but a short value inside a word is a coincidence
        return whole or (inside if len(target) >= 6 else [])

    def _scattered(self, words):
        """Words in order within 3 lines: a table cell that wraps has other cells between its parts."""
        places = []
        for place in self._exact(words[0]) if len(words) > 1 else []:
            last_line = self.line_of[place[0][0]] + 2
            limit = next((i for i in range(place[0][1], len(self.flat)) if self.line_of[i] > last_line), len(self.flat))
            for word in words[1:]:
                found = self._exact(word, place[-1][1], limit)
                if not found:
                    break
                place = place + found[0]
            else:
                if len(self.lines_at(place)) > 1:  # on one line, `_exact` is the judge
                    places.append(place)
        return places

    def find_long(self, text):
        """Places of a description. Where it is interrupted, by a page footer for example, match line by line."""
        places = []
        for part in text.split("\n"):
            found = self._exact(_flatten(part)[0])
            if found:
                places.append(found[0])
                continue
            part = _flatten(part)[0]
            start = 0
            for number in range(len(self.lines)):
                stop = start + len(_flatten(self.lines[number][1])[0])
                if stop - start >= 15 and self.flat[start:stop] in part:
                    places.append([(start, stop)])
                start = stop
        return places

    def lines_at(self, place):
        return {n for start, stop in place for n in range(self.line_of[start], self.line_of[stop - 1] + 1)}

    def locate(self, values, together):
        """{value: place}. Of several places, take the one closest to the other values.

        With `together`, a value far from all the others counts as not found.
        """
        places = {v: [(p, min(self.lines_at(p))) for p in self.find(v)] for v in dict.fromkeys(values)}
        places = {v: found for v, found in places.items() if found}
        chosen = {}
        for value, found in places.items():
            others = [[line for _, line in p] for v, p in places.items() if v != value]

            def distance(item):
                gaps = [min(NEAR, min(abs(item[1] - line) for line in lines)) for lines in others]
                return sum(gaps), bool(self.used[item[0][0][0]]), item[1]

            best = min(found, key=distance)
            if not (together and others and distance(best)[0] == NEAR * len(others)):
                chosen[value] = best[0]
        return chosen

    def locate_name(self, name):
        """The place of the candidate's name: a line of its own if possible, not the email address."""
        def rank(place):
            line = min(self.lines_at(place))
            text = self.lines[line][1]
            return _flatten(text)[0] != _flatten(name)[0], "@" in text, line

        return min(self.find(name), key=rank, default=None)

    def take(self, places):
        """Mark `places` as used and return their lines, including short gaps between them."""
        lines = set()
        for place in places:
            lines |= self.lines_at(place)
            for start, stop in place:
                self.used[start:stop] = True
        for a, b in zip(sorted(lines), sorted(lines)[1:]):
            gap = set(range(a + 1, b))
            if len(gap) <= MAX_GAP and self.lines[a][0] == self.lines[b][0] and not gap & self.owned:
                lines |= gap
        self.owned |= lines
        return sorted(lines)

    def extras(self, lines, least=5):
        """Those of `lines` that say more than the JSON, such as the level of a language.

        `least` is how many characters have to be new.
        """
        unused = np.bincount(np.array(self.line_of, int)[~self.used], minlength=len(self.lines))
        return [self.lines[n][1] for n in lines if unused[n] >= least]

    def quotes(self, lines):
        """[{page, quote, lines}], one for each page. `lines` tells which lines of the quote are neighbours."""
        pages = {}
        for n in sorted(lines):
            pages.setdefault(self.lines[n][0], []).append(n)
        return [
            {"page": page, "quote": "\n".join(self.lines[n][1] for n in numbers), "lines": numbers}
            for page, numbers in pages.items()
        ]

    def leftovers(self):
        """Lists of line numbers that no chunk owns, in chunks of a useful size."""
        groups, small = [], {}
        free = set(range(len(self.lines))) - self.owned
        # a heading is useful only above text of its own; the text below the others is in a chunk
        free -= {n for n in free if n + 1 not in free and _is_heading(self.lines[n][1])}
        for n in sorted(free):
            words = len(self.lines[n][1].split())
            follows = groups and groups[-1][-1] == n - 1 and self.lines[n - 1][0] == self.lines[n][0]
            if follows and sum(len(self.lines[i][1].split()) for i in groups[-1]) + words <= MAX_WORDS:
                groups[-1].append(n)
            else:
                groups.append([n])
        large = []
        for group in groups:
            if sum(len(self.lines[n][1].split()) for n in group) >= MIN_WORDS:
                large.append(group)
            else:
                small.setdefault(self.lines[group[0]][0], []).extend(group)
        return large + list(small.values())


def _flatten(text):
    """(letters and digits only, whether each directly follows the one before it)."""
    flat, joined, previous = [], [], False
    for char in unicodedata.normalize("NFKD", text).casefold():
        if char.isalnum() or char in "+#":  # keep C, C++ and C# apart
            flat.append(char)
            joined.append(previous)
            previous = True
        elif not unicodedata.combining(char):
            previous = False
    return "".join(flat), joined


def _is_heading(line):
    words = re.findall(r"\w+", line.lower())
    return len("".join(words)) < 3 or all(word in HEADING_WORDS for word in words)


def _headline(parts, *dates):
    text = ", ".join(p for p in parts if p)
    dates = " – ".join(d for d in dates if d)
    return f"{text} ({dates})" if dates else text


ENTRIES = {  # section: (field name in the table, keys in the order of the headline, date keys)
    "experience": ("experience", ("title", "company"), ("start_date", "end_date")),
    "projects": ("project", ("name",), ()),
    "education": ("education", ("degree", "field", "school"), ("start_date", "end_date")),
    "certifications": ("certification", ("name", "issuer"), ("date",)),
}


def index_resume(resume_id, resume, pages):
    """(chunks, table row, values that are not in the page text)."""
    source = PageText(pages)
    name = resume["name"] or (source.lines[0][1] if source.lines else resume_id)
    chunks, items, missing = [], [], []

    def add_chunk(kind, body, lines, extras=()):
        text = "\n".join([f"{name} | {kind}", *body, *extras])
        chunks.append({"resume_id": resume_id, "kind": kind, "text": text, "sources": source.quotes(lines)})

    def add_item(field, value, places, **more):
        lines = set().union(*(source.lines_at(p) for p in places))
        first = source.quotes(lines)[0] if lines else {"page": None, "quote": None, "lines": []}
        items.append({"field": field, "value": value, **first, **more})

    # the entries come first, so that contact details and skills do not claim their lines
    waiting = []
    for section, (field, keys, date_keys) in ENTRIES.items():
        for entry in resume[section]:
            values = [entry[k] for k in keys + date_keys if entry[k]]
            found = source.locate(values, together=True)
            missing += [v for v in values if v not in found]
            headline = _headline([entry[k] for k in keys], *(entry[k] for k in date_keys))
            add_item(field, headline, found.values(), **{k: entry[k] for k in date_keys})
            body, places = [headline], list(found.values())
            if entry.get("technologies"):
                body.append("Technologies: " + ", ".join(entry["technologies"]))
                tools = source.locate(entry["technologies"], together=False)
                missing += [t for t in entry["technologies"] if t not in tools]
                places += tools.values()
            if entry.get("description"):
                body.append(entry["description"])
                places += source.find_long(entry["description"])
            waiting.append((field, body, source.take(places)))

    contact = {k: resume[k] for k in ("name", "email", "phone", "location") if resume[k]}
    lists = {"skill": resume["skills"], "language": resume["languages"]}
    if contact:
        found = source.locate(contact.values(), together=False)
        if resume["name"] in found:
            found[resume["name"]] = source.locate_name(resume["name"])
        missing += [v for v in contact.values() if v not in found]
        for key, value in contact.items():
            add_item(key, value, [found[value]] if value in found else [])
        waiting.append(("contact", [f"{k}: {v}" for k, v in contact.items()], source.take(found.values())))
    for field, values in lists.items():
        if values:
            found = source.locate(values, together=False)
            missing += [v for v in values if v not in found]
            for value in values:
                add_item(field, value, [found[value]] if value in found else [])
            waiting.append((f"{field}s", [", ".join(values)], source.take(found.values())))

    for kind, body, lines in waiting:  # only now is it known which text is in no JSON value
        add_chunk(kind, body, lines, source.extras(lines, 2 if kind == "languages" else 5))
    for lines in source.leftovers():
        add_chunk("other", [source.lines[n][1] for n in lines], lines)
    return chunks, {"resume_id": resume_id, "name": name, "items": items}, missing


def load_resumes(input_dir):
    """Yield (resume_id, resume, pages, problem) for a folder of resumes, of extracted JSON, or of both.

    A JSON file takes precedence over extracting the resume with the same id again.
    """
    input_dir = Path(input_dir)
    validator = Draft202012Validator(load_schema())
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    files = find_resumes(input_dir, ignore={".json"})
    extracted = {}
    for path in sorted(input_dir.rglob("*.json")):
        try:
            resume = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            resume = None
        if not validator.is_valid(resume):
            print(f"warning: skipped {path}: not a resume in the format of resume.schema.json", file=sys.stderr)
        elif path.stem not in files and path.stem not in manifest:
            print(f"warning: skipped {path}: its resume is unknown; run extract first", file=sys.stderr)
        else:
            extracted[path.stem] = resume
    for resume_id in sorted(files.keys() | extracted.keys()):
        if resume_id not in extracted:
            _, pages, resume, problem = extract_one(files[resume_id])
            yield resume_id, resume, pages, problem
            continue
        try:
            if resume_id in files:
                pages = read_pages(files[resume_id])[1]
            else:
                known = manifest[resume_id]
                pages = cached_pages(known["sha256"]) or read_pages(known["path"])[1]
        except Exception as e:  # without its pages a resume cannot be cited, so leave it out
            yield resume_id, None, [], f"cannot read the file: {e}"
        else:
            yield resume_id, extracted[resume_id], pages, None


def build(input_dir, index_dir=INDEX):
    """Replace the index in `index_dir`. Returns the exit code."""
    chunks, candidates, skipped = [], [], []
    try:
        for resume_id, resume, pages, problem in load_resumes(input_dir):
            if not any(pages):
                skipped.append(resume_id)
                print(f"{resume_id}: SKIPPED, {problem or 'no text found'}", flush=True)
                continue
            new, row, missing = index_resume(resume_id, resume, pages)
            chunks += new
            candidates.append(row)
            note = f", FALLBACK, {problem}" if problem else ""
            if missing:
                note += f", not found in the page text: {'; '.join(missing)}"
            print(f"{resume_id}: {len(new)} chunks{note}", flush=True)
    except llm.LLMSetupError as e:
        print(e, file=sys.stderr)
        return 1
    if not candidates:
        print(f"No resume to index in {input_dir}", file=sys.stderr)
        return 1
    try:
        vectors = embed([c["text"] for c in chunks])
    except ModelError as e:
        print(e, file=sys.stderr)
        return 1
    index_dir = Path(index_dir)
    index_dir.mkdir(parents=True, exist_ok=True)
    np.savez(index_dir / "vectors.npz", **vectors._asdict())
    write_json(index_dir / "index.json", {"model": MODEL, "chunks": chunks, "candidates": candidates})
    print(f"{len(candidates)} resumes, {len(chunks)} chunks indexed, {len(skipped)} skipped")
    if llm.is_down():
        print("The LLM server stopped answering. Run the command again to finish.", file=sys.stderr)
        return 1
    return 0


def load(index_dir=INDEX):
    """(chunks, vectors, candidates) of the last `build`."""
    index_dir = Path(index_dir)
    try:
        data = json.loads((index_dir / "index.json").read_text(encoding="utf-8"))
        with np.load(index_dir / "vectors.npz") as saved:
            vectors = Vectors(**saved)
    except FileNotFoundError:
        raise ValueError(f"There is no complete index in {index_dir}. Run index first.") from None
    if data["model"] != MODEL or len(vectors.dense) != len(data["chunks"]):
        raise ValueError(f"The index in {index_dir} is incomplete or from another model. Run index again.")
    if any("lines" not in source for chunk in data["chunks"] for source in chunk["sources"]):
        raise ValueError(f"The index in {index_dir} is from an older version. Run index again.")
    return data["chunks"], vectors, data["candidates"]


def search(query, chunks, vectors, resume_ids=None, k=5, mode="hybrid"):
    """The k best chunks as [(score, chunk)], only from `resume_ids` if given.

    `mode` is "dense" (meaning), "sparse" (exact words) or "hybrid". Hybrid adds 1 / (RRF + rank)
    of both rankings, because their scores have different scales.
    """
    dense, sparse = similarity(embed([query]), vectors)
    allowed = [i for i, c in enumerate(chunks) if resume_ids is None or c["resume_id"] in resume_ids]
    rankings = []
    if mode != "sparse":
        rankings.append(sorted(allowed, key=lambda i: -dense[i]))
    if mode != "dense":  # a chunk that shares no word with the query has no rank
        rankings.append(sorted((i for i in allowed if sparse[i] > 0), key=lambda i: -sparse[i]))
    if mode == "hybrid":
        scores = Counter()
        for ranking in rankings:
            for rank, i in enumerate(ranking, 1):
                scores[i] += 1 / (RRF + rank)
        best = scores.most_common(k)
    else:
        best = [(i, float((dense if mode == "dense" else sparse)[i])) for i in rankings[0][:k]]
    return [(score, chunks[i]) for i, score in best]
