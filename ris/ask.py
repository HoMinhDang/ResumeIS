"""Questions -> answers with citations. The LLM works as an agent: it picks a tool, reads what the
tool returns, and repeats this a few times before it answers.

The tools and the checks are plain code; only `scan` asks the LLM again. Whatever a tool shows gets
a code (E1, E2, ...). The LLM cites these codes, and the code fills in resume and page and takes the
quote from the page itself, so a citation cannot be invented.
"""
import json
import re
import sys
import unicodedata
from datetime import date
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from . import llm
from .career import career, length
from .config import ROOT, STORE
from .embed import ModelError
from .index import PageText, _flatten, load, search

PROMPTS = Path(__file__).parent / "prompts"
JOB_DESCRIPTION = ROOT / "data/job_description.md"
TRACE = STORE / "ask_trace.jsonl"  # every step of the last run, to find out why an answer is wrong
ROUNDS = 4  # LLM steps for one question; the last one has to be the answer
MAX_SCANS = 2
MAX_PEOPLE = 5  # for get_profile
TOP_K = 5  # passages per named person
TOP_K_ALL = 20  # passages when searching everyone
MAX_CHARS = 24000  # about 6000 tokens; the most that one tool shows
FIELDS = "skill language job current_job latest_job project education certification location text".split()
SORT = ["most_years", "fewest_years", "earliest_start"]
CLOSE = 0.9  # the least closeness of each word in a close match
CONFUSED = [set("il1"), set("o0"), set("s5"), set("b8")]  # characters that OCR takes for each other
GAP = "\n…\n"  # in a citation, where lines of the page are left out
NOT_SUPPORTED = "The resumes do not contain a passage that supports an answer to this question."


def _object(**properties):
    return {
        "type": "object", "additionalProperties": False, "required": list(properties), "properties": properties
    }


def _list(items):
    return {"type": "array", "items": items}


TEXT, FLAG = {"type": "string"}, {"type": "boolean"}
YEARS = {"type": ["number", "null"]}
ANSWER = _object(  # the server keeps this order, so the LLM picks its evidence before it writes the answer
    tool={"const": "answer"}, citations=_list(_object(evidence=TEXT, quote=TEXT)), answerable=FLAG, answer=TEXT,
    resume_ids=_list(TEXT),
)
ACTIONS = [
    _object(
        tool={"const": "find_candidates"},
        conditions=_list(_object(field={"enum": FIELDS}, values=_list(TEXT), exclude=FLAG)),
        min_years=YEARS, max_years=YEARS, sort_by={"enum": [*SORT, None]},
    ),
    _object(tool={"const": "get_profile"}, people=_list(TEXT)),
    _object(tool={"const": "search"}, query=TEXT, people={"type": ["array", "null"], "items": TEXT}),
    _object(tool={"const": "scan"}, criterion=TEXT),
    ANSWER,
]
STEP = _object(thought=TEXT, action={"anyOf": ACTIONS})
LAST_STEP = _object(thought=TEXT, action=ANSWER)
KINDS = ["stated in a resume", "missing from a resume", "complete list or total", "job description"]
VERDICT = _object(claims=_list(_object(  # in this order: what is claimed, what the quotes say, whether that is the same
    claim=TEXT, kind={"enum": KINDS}, quotes_say=TEXT, same=FLAG, citations=_list({"type": "integer"}),
)))
SCAN = _object(matches=_list(_object(resume_id=TEXT, lines=_list({"type": "integer"}))))


# --- Words that are nearly the same ---

@lru_cache(maxsize=100_000)
def word_closeness(a, b):
    """1 for equal words, less for each difference: 1/4 of a letter if OCR often makes that error, else a whole one.

    A digit only matches itself or a letter that looks like it, and a word of up to 3 letters only itself.
    """
    if a == b:
        return 1.0
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 2:
        return 0.0
    never = len(a) + len(b)

    def swap(x, y):
        if x == y:
            return 0
        if any(x in group and y in group for group in CONFUSED) and not (x.isdigit() and y.isdigit()):
            return 0.25
        return never if x.isdigit() or y.isdigit() else 1

    def gap(x):
        return never if x.isdigit() else 1

    cost = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]  # edit distance
    for i in range(len(a) + 1):
        for j in range(len(b) + 1):
            options = [cost[i - 1][j] + gap(a[i - 1])] if i else []
            options += [cost[i][j - 1] + gap(b[j - 1])] if j else []
            options += [cost[i - 1][j - 1] + swap(a[i - 1], b[j - 1])] if i and j else []
            options += [cost[i - 2][j - 1] + 0.25] if a[max(i - 2, 0):i] == "rn" and b[j - 1:j] == "m" else []
            options += [cost[i - 1][j - 2] + 0.25] if a[i - 1:i] == "m" and b[max(j - 2, 0):j] == "rn" else []
            cost[i][j] = min(options, default=0)
    return max(0.0, 1 - cost[-1][-1] / max(len(a), len(b)))


def closeness(text, value):
    """How well some words of `text` match `value`: 1 if it occurs there, 0 if one word is not even close."""
    if contains(text, value):
        return 1.0
    wanted, words = ([w for w in (_flatten(word)[0] for word in part.split()) if w] for part in (value, text))
    best = 0.0
    for start in range(len(words) - len(wanted) + 1) if wanted else ():
        scores = []
        for a, b in zip(wanted, words[start:]):
            scores.append(word_closeness(a, b))
            if scores[-1] < CLOSE:
                break
        else:
            best = max(best, sum(s * len(w) for s, w in zip(scores, wanted)) / sum(map(len, wanted)))
    return best


# --- Names in the question ---

STARTERS = set(
    "a an and are at before between by can compare could did do does for from had has have how if in is list name of on"
    " please show since tell that the these to was were what when where which who whose why will with would".split()
)


def _similar(a, b):
    a, b = _flatten(a)[0], _flatten(b)[0]
    return SequenceMatcher(None, a, b).ratio() >= 0.9 or word_closeness(a, b) >= CLOSE


def names_in(question, names):
    """({ids that the question names}, [(phrase, id)] for people with only part of that name).

    `names` is {resume_id: name}. "Maya" names Maya Bennett; "Daniel Brown" does not name Daniel Brooks.
    """
    phrases, phrase = [], []
    for word in question.split():
        clean = re.sub(r"['’]s?$", "", word.strip("\"'“”‘’()[],.;:?!"))
        if clean[:1].isupper() and (phrase or clean.lower() not in STARTERS):
            phrase.append(clean)
        else:
            phrases.append(phrase)
            phrase = []
        if clean != word.lstrip("\"'“”‘([") and phrase:  # punctuation or 's ends the name
            phrases.append(phrase)
            phrase = []
    phrases.append(phrase)
    lowered = f" {' '.join(re.findall(r'[^\W_]+', question.casefold()))} "
    named = {i for i, name in names.items() if f" {' '.join(re.findall(r'[^\W_]+', name.casefold()))} " in lowered}
    named |= {i for i in names if re.search(rf"(?<!\w){re.escape(i)}(?!\w)", question)}
    near = []
    for phrase in filter(None, phrases):
        whole, part = set(), []
        for resume_id, name in names.items():
            words = name.split()
            if words and all(any(_similar(p, w) for w in words) for p in phrase):
                whole.add(resume_id)
            elif words and len(phrase) > 1 and (_similar(phrase[0], words[0]) or _similar(phrase[-1], words[-1])):
                part.append((" ".join(phrase), resume_id))
        named |= whole
        near += [] if whole else part
    return named, [(phrase, i) for phrase, i in near if i not in named]


# --- Evidence ---

def _plain(text):
    text = unicodedata.normalize("NFKD", text).casefold()
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def contains(text, value):
    """Whether `value` occurs in `text` as whole words. C does not occur in C++ or C#."""
    value = _plain(value)
    return bool(value) and (
        re.search(rf"(?<![\w+#]){re.escape(value)}(?![\w+#])", _plain(text)) is not None
        or _flatten(text)[0] == _flatten(value)[0] != ""
    )


def _words(text):
    return {w for w in (_flatten(word)[0] for word in re.findall(r"[^\W_]+[+#]*", text)) if w}


def _rows(sources):
    """[(page, line number, line)] for all lines of `sources`."""
    return [(s["page"], n, line) for s in sources for n, line in zip(s["lines"], s["quote"].split("\n"))]


def _quote(lines):
    """One quote from {line number: line}, with a mark where lines of the page are left out."""
    text, previous = "", None
    for number, line in sorted(lines.items()):
        text += ("" if previous is None else "\n" if number == previous + 1 else GAP) + line
        previous = number
    return text


# what the program added to the text of a passage: its heading, labels, and the calculated length of a job
ADDED = re.compile(r"^.* \| [a-z]+$|^(?:name|email|phone|location|Technologies): |[(\[]?length: [^)\]\n]*[)\]]?", re.MULTILINE)


def original_lines(quote, sources):
    """[(page, line number, line)]: the lines of `sources` that say what `quote` says, or [] if none do.

    The LLM sees the extracted text, in which an entry can be put together differently than on the
    page. So the parts of the quote may stand in other places, and a few words may differ, but every
    number has to be there.
    """
    quote = ADDED.sub("", quote).strip()
    text, words = PageText([s["quote"] for s in sources]), _words(quote)

    def in_one_piece():
        return next((text.lines_at(place) for place in text.find(quote)), ())

    def in_parts():
        parts = [part for part in re.split(r"[,;()\n•]|\s[-–—|]\s", quote) if _flatten(part)[0]]
        return {n for place in text.locate(parts, together=False).values() for n in text.lines_at(place)}

    def with_other_words():
        best = (0, 0, ())
        for size in (1, 2, 3, 4):
            for start in range(len(text.lines) - size + 1):
                lines = tuple(range(start, start + size))
                share = len(words & _words(" ".join(text.lines[n][1] for n in lines))) / len(words)
                best = max(best, (share, -size, lines), key=lambda b: b[:2])
        return best[2]

    def line_by_line():
        return {n for place in text.find_long(quote) for n in text.lines_at(place)}

    for option in (in_one_piece, in_parts, with_other_words, line_by_line) if words else ():
        lines = option()
        found = " ".join(text.lines[n][1] for n in sorted(lines))
        enough = option is in_one_piece or len(words & _words(found)) >= 0.8 * len(words)
        if lines and enough and set(re.findall(r"\d+", quote)) <= set(re.findall(r"\d+", found)):
            rows = _rows(sources)
            return [rows[n] for n in sorted(lines)]
    return []


def _inside(citation, other):
    """Whether `other` is from the same page and has all lines of `citation` and more."""
    place = lambda c: (c["resume_id"], c["page"])
    return place(citation) == place(other) and set(citation["quote"].split("\n")) < set(other["quote"].split("\n"))


class Corpus:
    """The index, prepared for the tools. `today` is a (year, month)."""

    def __init__(self, chunks, vectors, candidates, today):
        self.chunks, self.vectors, self.today = chunks, vectors, today
        self.names = {row["resume_id"]: row["name"] for row in candidates}
        self.passages = {resume_id: [] for resume_id in self.names}  # evidence made from chunks
        self.items = {}  # evidence made from the table
        self.careers, self.career_notes = {}, {}
        for n, chunk in enumerate(chunks):
            self.passages[chunk["resume_id"]].append({**chunk, "key": ("chunk", n)})
        self.part_of = {}  # (resume id, line number): the chunk that has this line
        for n, chunk in enumerate(chunks):
            for number in (number for source in chunk["sources"] for number in source["lines"]):
                self.part_of.setdefault((chunk["resume_id"], number), n)
        self.by_chunk = {e["key"][1]: e for passages in self.passages.values() for e in passages}
        for row in candidates:
            self._add_candidate(row["resume_id"], row["items"])

    def _add_candidate(self, resume_id, items):
        jobs = [item for item in items if item["field"] == "experience"]
        summary = career(jobs, self.today)
        lengths = [f"length: {length(*span)}" if span else None for span in summary["jobs"]]
        # `index` writes one passage per job, in the same order
        for passage, text in zip((p for p in self.passages[resume_id] if p["kind"] == "experience"), lengths):
            if text:
                passage["text"] += f"\n({text})"
        evidence, position = [], 0
        for n, item in enumerate(items):
            field, text, extra = item["field"], item["value"], {}
            if field == "experience":
                extra = {"current": position in summary["current"], "latest": position in summary["latest"]}
                text += f" [{lengths[position]}]" if lengths[position] else ""
                field, position = "job", position + 1
            sources = [{k: item[k] for k in ("page", "quote", "lines")}] if item["page"] else []
            evidence.append({"key": ("item", resume_id, n), "resume_id": resume_id, "kind": field, "text": text,
                             "value": item["value"], "sources": sources, **extra})
        self.items[resume_id] = evidence
        self.careers[resume_id] = summary
        if summary["months"] is not None:
            started = summary["started"]
            text = f"{length(summary['months'], summary['exact'])} in all jobs together, since {started // 12}"
            sources = [s for e in evidence if e["kind"] == "job" for s in e["sources"]]
            self.career_notes[resume_id] = {"key": ("career", resume_id), "resume_id": resume_id,
                                            "kind": "total experience", "text": text, "sources": sources}

    def resolve(self, people):
        """(resume ids, names that nobody has)."""
        found, unknown = [], []
        for person in people:
            ids = [person] if person in self.names else [
                i for i, name in self.names.items()
                if person.split() and all(any(_similar(p, w) for w in name.split()) for p in person.split())
            ]
            found += ids
            unknown += [] if ids else [person]
        return list(dict.fromkeys(found)), unknown

    def matches(self, resume_id, field, values):
        """(closeness, evidence that this candidate has one of `values` in `field`).

        Close matches count only if there is no exact one: OCR may have misread the word on this resume.
        """
        def score(text):
            return max((closeness(text, v) for v in values), default=0)

        if field == "text":
            scored = []
            for passage in self.passages[resume_id]:
                lines = passage["text"].split("\n")[1:]
                scored += [(score(line), passage, n, line) for n, line in enumerate(lines)]
            best = max((s for s, *_ in scored), default=0)
            hits = {}
            for s, passage, n, line in scored:
                if s and s == best:
                    hits.setdefault(passage["key"], (passage, []))[1].append(line)
            found = []
            for passage, lines_hit in hits.values():
                head, *lines = passage["text"].split("\n")
                title = lines[:1] if passage["kind"] in ("experience", "project") and lines[0] not in lines_hit else []
                found.append({**passage, "key": (*passage["key"], *lines_hit), "text": "\n".join([head, *title, *lines_hit])})
            return best, found
        flag = {"current_job": "current", "latest_job": "latest"}.get(field)
        kind = "job" if flag else field
        scored = [(score(e["value"]), e) for e in self.items[resume_id] if e["kind"] == kind and (not flag or e[flag])]
        best = max((s for s, _ in scored), default=0)
        return best, [e for s, e in scored if s and s == best]


# --- The agent ---

class Agent:
    """Answers one question. `steps` keeps what happened."""

    def __init__(self, question, corpus, use_cache=True):
        self.question, self.corpus, self.use_cache = question, corpus, use_cache
        self.codes, self.evidence, self.steps = {}, {}, []
        self.scans, self.reminded = 0, set()

    def run(self):
        """{answer, citations, answerable, resume_ids}. Raises LLMError."""
        messages = [{"role": "system", "content": self._instructions()}, {"role": "user", "content": self._opening()}]
        done, last = set(), False
        while True:
            last = last or len(self.steps) >= ROUNDS - 1
            reply = llm.ask_json(messages, LAST_STEP if last else STEP, self.use_cache)
            action = reply["action"]
            step = {"thought": reply["thought"], "action": action}
            self.steps.append(step)
            if action["tool"] == "answer":
                result, objection = self._check(action, last)
                if not objection:
                    return result
                text = objection
            else:
                key = json.dumps(action, sort_keys=True)
                if key in done:
                    last, text = True, "You already did exactly this. Answer now with the evidence you have."
                else:
                    done.add(key)
                    text = getattr(self, "_" + action["tool"])(**{k: v for k, v in action.items() if k != "tool"})
            step["result"] = text
            if len(self.steps) >= ROUNDS - 1:
                text += "\n\nThis was the last action. Your next step has to be the answer."
            messages += [
                {"role": "assistant", "content": json.dumps(reply, ensure_ascii=False)},
                {"role": "user", "content": text},
            ]

    def _instructions(self):
        values = {
            "rounds": str(ROUNDS), "today": "{}-{:02}".format(*self.corpus.today),
            "candidates": "\n".join(f"{i}: {name}" for i, name in self.corpus.names.items()),
            "job_description": JOB_DESCRIPTION.read_text(encoding="utf-8").strip(),
        }
        text = (PROMPTS / "ask.txt").read_text(encoding="utf-8")
        return re.sub(r"\{(rounds|today|candidates|job_description)\}", lambda m: values[m[1]], text)

    def _opening(self):
        named, near = names_in(self.question, self.corpus.names)
        self.named, self.near = named, near
        lines = [f"Question: {self.question}"]
        if named:
            lines.append("Candidates it names: " + ", ".join(f"{self.corpus.names[i]} ({i})" for i in sorted(named)))
        lines += [f'Nobody is called "{phrase}". {self.corpus.names[i]} is a different person.' for phrase, i in near]
        return "\n".join(lines)

    # The tools. Each returns the text that the LLM reads.

    def _find_candidates(self, conditions, min_years, max_years, sort_by):
        corpus = self.corpus
        conditions = [c for c in conditions if any(v.strip() for v in c["values"])]
        if not conditions and min_years is None and max_years is None and not sort_by:
            return "Nothing to look for: give at least one condition with a value, a limit of years or an order."
        by_years = min_years is not None or max_years is not None or sort_by
        found, counts, close = {}, [0] * len(conditions), {}
        for resume_id in corpus.names:
            months, evidence, fits = corpus.careers[resume_id]["months"], [], True
            for n, condition in enumerate(conditions):
                score, hits = corpus.matches(resume_id, condition["field"], condition["values"])
                counts[n] += bool(hits)
                fits &= bool(hits) != condition["exclude"]
                evidence += [] if condition["exclude"] else hits[:3]
                if 0 < score < 1:
                    close[resume_id] = min(score, close.get(resume_id, 1))
            if by_years:
                fits &= months is not None
                fits = fits and (min_years or 0) * 12 <= months <= (months if max_years is None else max_years * 12)
                evidence += [corpus.career_notes[resume_id]] if fits else []
            if fits:
                # without any evidence so far, show in what the excluded value was looked for
                found[resume_id] = evidence or [
                    e for e in corpus.items[resume_id] if e["kind"] == conditions[0]["field"]
                ] or corpus.items[resume_id][:1]
        order = {
            "most_years": lambda i: -corpus.careers[i]["months"],
            "fewest_years": lambda i: corpus.careers[i]["months"],
            "earliest_start": lambda i: corpus.careers[i]["started"],
        }
        people = sorted(found, key=order[sort_by] if sort_by else lambda i: -close.get(i, 1))
        lines = [f"{len(people)} of {len(corpus.names)} candidates meet all conditions."]
        for condition, count in zip(conditions, counts):
            lines.append(f"- {condition['field']} {' or '.join(condition['values'])}: {count} candidates"
                         + (" (excluded)" if condition["exclude"] else ""))
        if not people:
            lines.append("This does not prove that nobody fits: try another spelling, the field text, or search.")
        if close.keys() & found.keys():
            lines.append("A close match differs by a letter or two, mostly because the scan was misread. Count it if it"
                         " clearly means the same word.")
        blocks = [
            [f"{corpus.names[i]} ({i})" + (f", close match {close[i]:.2f}" if i in close else "")] + found[i] for i in people
        ]
        return "\n".join(lines) + self._show(blocks)

    def _get_profile(self, people):
        ids, unknown = self.corpus.resolve(people)
        lines = [f'No candidate is called "{name}".' for name in unknown]
        if len(ids) > MAX_PEOPLE:
            lines.append(f"Only the first {MAX_PEOPLE} of {len(ids)} people are shown.")
        blocks = []
        for i in ids[:MAX_PEOPLE]:
            note = self.corpus.career_notes.get(i)
            blocks.append([f"{self.corpus.names[i]} ({i})"] + ([note] if note else []) + self.corpus.passages[i])
        return "\n".join(lines) + self._show(blocks)

    def _search(self, query, people):
        ids, unknown = self.corpus.resolve(people or [])
        lines = [f'No candidate is called "{name}".' for name in unknown]
        if people and not ids:
            return "\n".join(lines)
        found = []
        for only in [{i} for i in ids[:MAX_PEOPLE]] or [None]:
            k = TOP_K_ALL if only is None else TOP_K
            found += search(query, self.corpus.chunks, self.corpus.vectors, only, k)
        numbers = {id(chunk): n for n, chunk in enumerate(self.corpus.chunks)}
        lines.append("The closest passages, best first. They may still be about something else.")
        return "\n".join(lines) + self._show([["", self.corpus.by_chunk[numbers[id(chunk)]]] for _, chunk in found])

    def _scan(self, criterion):
        if self.scans >= MAX_SCANS:
            return "No more scans are possible for this question."
        self.scans += 1
        lines, summaries = {}, {}  # numbered over everyone, so that a number is never ambiguous
        for resume_id, name in self.corpus.names.items():
            text = [f"[{resume_id}] {name}"]
            for e in [*filter(None, [self.corpus.career_notes.get(resume_id)]), *self.corpus.items[resume_id]]:
                if e["kind"] not in ("name", "email", "phone"):
                    lines[len(lines) + 1] = e
                    text.append(f"{len(lines)} {e['kind']}: {e['text']}")
            summaries[resume_id] = "\n".join(text)
        batches = [[]]
        for summary in summaries.values():
            if batches[-1] and sum(map(len, batches[-1])) + len(summary) > MAX_CHARS:
                batches.append([])
            batches[-1].append(summary)
        prompt, blocks = (PROMPTS / "scan.txt").read_text(encoding="utf-8"), []
        for batch in batches:
            content = "<candidates>\n" + "\n\n".join(batch) + f"\n</candidates>\n\nCriterion: {criterion}"
            messages = [{"role": "system", "content": prompt}, {"role": "user", "content": content}]
            for match in llm.ask_json(messages, SCAN, self.use_cache)["matches"]:
                i = match["resume_id"].strip("[]")
                evidence = [lines[n] for n in match["lines"] if n in lines and lines[n]["resume_id"] == i]
                if evidence:
                    blocks.append([f"{self.corpus.names[i]} ({i})"] + evidence[:5])
        return f"{len(blocks)} candidates were picked for this criterion." + self._show(blocks)

    def _show(self, blocks):
        """Text for `blocks` of [title, evidence, ...], with a code for each piece of evidence."""
        text, left_out = ["\n<evidence>"], []
        size = 0
        for title, *evidence in blocks:
            lines = [title] if title else []
            for e in evidence:
                if e["key"] in self.codes:
                    lines.append(f"[{self.codes[e['key']]}] {self.corpus.names[e['resume_id']]}, shown above")
                    continue
                pages = " and ".join(str(p) for p in sorted({s["page"] for s in e["sources"]})) or "unknown"
                kind = "" if e["key"][0] == "chunk" else f", {e['kind']}"
                separator = "\n" if e["key"][0] == "chunk" else " "
                line = f"[E{len(self.codes) + 1}] {e['resume_id']}, page {pages}{kind}:{separator}{e['text']}"
                if size + len(line) > MAX_CHARS:
                    left_out.append(title or self.corpus.names[e["resume_id"]])
                    break
                size += len(line)
                self.codes[e["key"]] = code = f"E{len(self.codes) + 1}"
                self.evidence[code] = e
                lines.append(line)
            text += lines
        text.append("</evidence>")
        if left_out:
            text.append("Too long to show completely: " + ", ".join(dict.fromkeys(left_out)))
        return "\n".join(text) if blocks else ""

    # The checks on the answer.

    def _check(self, action, last):
        """(result, None), or (None, what the LLM has to correct)."""
        refusal = {"answer": action["answer"], "citations": [], "answerable": False, "resume_ids": []}
        tools = {step["action"]["tool"] for step in self.steps}
        if not action["answerable"]:
            looked = tools & {"search", "get_profile", "scan"}
            if not looked and not self.near and "proof" not in self.reminded and self._remind("refusal", last):
                return None, "Before you give up, look for it with search, in other words."
            return refusal, None
        ids = [i for i in self.corpus.resolve(action["resume_ids"])[0]]
        if len(ids) > 1 and not self.named and not tools & {"find_candidates", "scan"} and self._remind("list", last):
            return None, "search shows only the best passages. Check with find_candidates that nobody is missing."
        lines, notes, problems = {}, {}, []
        for citation in action["citations"]:
            found = self._cite(**citation)
            for place, page, number, text in found:
                lines.setdefault((*place, page), {})[number] = text
                notes.setdefault((place[0], number), set()).update(self._calculated(citation["evidence"]))
            if not found:
                problems.append(f'{citation["evidence"]}: "{citation["quote"]}"')
        citations, calculated = [], []
        for (resume_id, _, page), found in lines.items():
            citation = {"resume_id": resume_id, "page": page, "quote": _quote(found)}
            if citation not in citations:
                citations.append(citation)
                calculated.append(sorted(set().union(*(notes[resume_id, number] for number in found))))
        whole = [n for n, c in enumerate(citations) if not any(_inside(c, other) for other in citations)]
        citations, calculated = [citations[n] for n in whole], [calculated[n] for n in whole]
        if not citations:
            if "citations" not in self.reminded:
                self.reminded.add("citations")
                return None, ("No citation could be confirmed. Cite the codes of the evidence with a short exact quote,"
                              " or set answerable to false. Not confirmed: " + ("; ".join(problems) or "none given"))
            return refusal | {"answer": NOT_SUPPORTED}, None
        self.steps[-1]["rejected_citations"] = problems
        citations, unproven = self._verify(action["answer"], citations, calculated)
        if unproven and "proof" not in self.reminded:
            self.reminded.add("proof")
            return None, ("A check found no citation that proves: " + "; ".join(unproven) + ". Leave it out if the question"
                          " does not ask for it; otherwise cite evidence that says it directly. If there is no such evidence, set"
                          " answerable to false.")
        if not citations:
            return refusal | {"answer": NOT_SUPPORTED}, None
        return {"answer": action["answer"], "citations": citations, "answerable": True, "resume_ids": ids}, None

    def _calculated(self, evidence):
        """The lengths of time that the program added to this evidence."""
        e = self.evidence[evidence.strip("[] ")]
        return [e["text"]] if e["key"][0] == "career" else re.findall(r"length: [^)\]\n]+", e["text"])

    def _verify(self, answer, citations, calculated):
        """(the citations that prove something, the claims of the answer that none of them proves).

        A second look at the finished answer: this LLM call sees only the question, the answer and the quotes.
        """
        lines = [f"Question: {self.question}", f"Answer: {answer}", "", "Citations"]
        for n, (c, notes) in enumerate(zip(citations, calculated), 1):
            lines.append(f"[{n}] {self.corpus.names[c['resume_id']]}, page {c['page']}:\n{c['quote']}")
            lines += [f"(calculated from these dates: {note})" for note in notes]
        messages = [
            {"role": "system", "content": (PROMPTS / "verify.txt").read_text(encoding="utf-8")},
            {"role": "user", "content": "\n".join(lines)},
        ]
        try:
            claims = llm.ask_json(messages, VERDICT, self.use_cache)["claims"]
        except llm.LLMError:
            claims = []
        self.steps[-1]["claims"] = claims
        if not claims:  # the check said nothing, which is no reason to reject the answer
            return citations, []
        used = {n for claim in claims if claim["same"] or claim["kind"] != KINDS[0] for n in claim["citations"]}
        unproven = [c["claim"] for c in claims if c["kind"] == KINDS[0] and not (c["same"] and c["citations"])]
        return [c for n, c in enumerate(citations, 1) if n in used], unproven

    def _remind(self, topic, last):
        """Whether to send the LLM back to work, at most once for each topic."""
        if last or topic in self.reminded:
            return False
        self.reminded.add(topic)
        return True

    def _cite(self, evidence, quote):
        """[((resume id, part of the resume), page, line number, line)] for the lines that say `quote`.

        Lines of one part, such as a job or the skills, become one citation: a date alone would prove little.
        """
        e = self.evidence.get(evidence.strip("[] "))
        if not e:
            return []
        if "length:" in quote and not ADDED.sub("", quote).strip():
            quote = e["text"].split("\n")[1]  # only the calculated length: cite the line with the dates
        # one value of the table has only one place, and a total rests on all jobs
        rows = [] if e["key"][0] == "item" else original_lines(quote, e["sources"])
        if not rows and e["key"][0] in ("item", "career"):
            rows = _rows(e["sources"])
        owner = e["resume_id"]
        part = lambda n: "all jobs" if e["key"][0] == "career" else self.corpus.part_of.get((owner, n))
        return [((owner, part(number)), page, number, line) for page, number, line in rows]


# --- The command ---

def read_questions(path):
    """[(id, question)], one for each line that is not empty. A line that cannot be read has question None."""
    questions = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            data = json.loads(line)
        except ValueError:
            data = None
        if isinstance(data, str):
            data = {"question": data}
        elif not isinstance(data, dict):
            data = {}
        text = next((data[k] for k in ("question", "query", "text") if isinstance(data.get(k), str)), "").strip()
        questions.append((data.get("id", number), text or None))
    return questions


def answer_one(question, corpus, use_cache=True):
    """The result of `Agent.run` plus `steps` and `error`. A technical failure is an answer "[ERROR] ..."."""
    failed = {"citations": [], "answerable": False, "resume_ids": []}
    if question is None:
        return failed | {"answer": "[ERROR] no question in this line", "steps": [], "error": "no question"}
    agent = Agent(question, corpus, use_cache)
    try:
        return agent.run() | {"steps": agent.steps, "error": None}
    except llm.LLMError as e:
        return failed | {"answer": f"[ERROR] {e}", "steps": agent.steps, "error": str(e)}


def run(questions_path, output_path):
    """Returns the exit code. Every question gets one line, also when it fails."""
    questions = read_questions(questions_path)
    today = date.today()
    try:
        corpus = Corpus(*load(), (today.year, today.month))
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    stopped, errors = None, 0
    TRACE.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as output, open(TRACE, "w", encoding="utf-8") as trace:
        for n, (question_id, question) in enumerate(questions, 1):
            if not stopped:
                try:
                    result = answer_one(question, corpus)
                except (llm.LLMSetupError, ModelError) as e:  # no question can work, but each still gets its line
                    stopped = str(e)
                    print(e, file=sys.stderr)
            if stopped:
                result = {"answer": f"[ERROR] {stopped}", "citations": [], "answerable": False, "error": stopped}
            line = {"id": question_id} | {k: result[k] for k in ("answer", "citations", "answerable")}
            output.write(json.dumps(line, ensure_ascii=False) + "\n")
            output.flush()
            trace.write(json.dumps({"id": question_id, "question": question} | result, ensure_ascii=False) + "\n")
            errors += bool(result["error"])
            note = "ERROR" if result["error"] else "answered" if result["answerable"] else "not found"
            print(f"[{n}/{len(questions)}] {question_id}: {note}", flush=True)
    print(f"{len(questions) - errors} questions done, {errors} errors")
    if llm.is_down():
        print("The LLM server stopped answering. Run the command again to finish.", file=sys.stderr)
    return 1 if stopped or llm.is_down() else 0
