"""Labels -> metrics. Runs extract, index and ask on data/resumes and compares the results with labels/.

Extraction   Precision, recall and F1 of each field, from counts of correct (TP), wrong or extra (FP)
             and missing (FN) values. A wrong value is one FP and one FN.
Retrieval    Search with the question over all resumes. Recall@K is the share of the labelled evidence
             in the first K chunks, MRR is 1 / rank of the first chunk with evidence; both are means
             over the answerable questions.
QA           Correctness of the answers by an LLM judge and by code, citation accuracy, and the share
             of unanswerable questions that are refused. The judge is compared with human grades.

A technical failure counts as wrong everywhere. The functions below define each metric exactly.
"""
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

from . import index, llm
from .ask import Corpus, _object, _words, answer_one, contains
from .career import parse
from .config import ROOT, STORE, env
from .embed import ModelError
from .extract import extract_one, write_json
from .index import _flatten
from .read import find_resumes

RESUMES = ROOT / "data/resumes"
EVAL_STORE = STORE / "eval"  # separate, so that eval does not replace the index of the user
JUDGE_PROMPT = Path(__file__).parent / "prompts/judge.txt"
TODAY = (2026, 12)  # what "Present" means; fixed, so that the results do not change with the calendar
KS = (1, 3, 5, 10)
SIMILAR = 0.9  # texts at least this similar are equal, which allows for a misread letter
MIN_HUMAN_GRADES = 10

ENTRIES = {  # list fields: (what identifies an entry, all scored sub-fields); descriptions are not scored
    "education": (("school",), ("school", "degree", "field", "start_date", "end_date")),
    "experience": (("company", "title"), ("company", "title", "start_date", "end_date")),
    "projects": (("name",), ("name", "technologies")),
    "certifications": (("name",), ("name", "issuer", "date")),
}
FIELDS = ("name", "email", "phone", "education", "experience", "skills", "projects", "certifications")


# --- Extraction ---

def similarity(a, b):
    return SequenceMatcher(None, _flatten(a or "")[0], _flatten(b or "")[0], autojunk=False).ratio() if a and b else 0


def equal(field, a, b):
    """Whether two values of `field` say the same. Case, spaces and punctuation never matter."""
    if field == "email":
        return "".join(a.split()).lower() == "".join(b.split()).lower()
    if field == "phone":
        return re.sub(r"\D", "", a) == re.sub(r"\D", "", b)
    if field.endswith("date"):
        a_date, b_date = (parse(text, (9999, 1)) for text in (a, b))  # "Present" equals only "Present"
        if a_date and b_date:
            return a_date == b_date
    if field in ("name", "skills") or field.endswith("date"):
        return _flatten(a)[0] == _flatten(b)[0]
    return re.findall(r"\d", a) == re.findall(r"\d", b) and similarity(a, b) >= SIMILAR


def compare(field, predicted, expected):
    """(TP, FP, FN) of a single value, or of a list of values in any order."""
    if not isinstance(expected, list):
        predicted, expected = ([v] if v else [] for v in (predicted, expected))
    rest, hits = list(predicted), 0
    for value in expected:
        match = max((p for p in rest if equal(field, p, value)), key=lambda p: similarity(p, value), default=None)
        if match is not None:
            rest.remove(match)
            hits += 1
    return hits, len(predicted) - hits, len(expected) - hits


def compare_entries(section, predicted, expected):
    """(TP, FP, FN) over the sub-fields. Each entry is first paired with the most similar one."""
    keys, fields = ENTRIES[section]
    pairs = []
    for p, a in enumerate(predicted):
        for e, b in enumerate(expected):
            likeness = sum(similarity(a[k], b[k]) for k in keys) / len(keys)
            if likeness >= 0.5:
                same = sum(compare(f"{section}.{f}", a[f], b[f])[0] for f in fields)  # tells two jobs at one company apart
                pairs.append((likeness, same, p, e))
    partner = {}
    for _, _, p, e in sorted(pairs, key=lambda pair: (-pair[0], -pair[1])):
        if p not in partner and e not in partner.values():
            partner[p] = e
    nothing = {f: [] if f == "technologies" else None for f in fields}
    both = [(a, expected[partner[p]] if p in partner else nothing) for p, a in enumerate(predicted)]
    both += [(nothing, b) for e, b in enumerate(expected) if e not in partner.values()]
    return add(compare(f"{section}.{f}", a[f], b[f]) for a, b in both for f in fields)


def add(counts):
    return tuple(map(sum, zip((0, 0, 0), *counts)))


def scores(counts):
    tp, fp, fn = counts
    return {
        "precision": ratio(tp, tp + fp), "recall": ratio(tp, tp + fn), "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "tp": tp, "fp": fp, "fn": fn,
    }


def ratio(part, whole):
    return round(part / whole, 4) if whole else None


def score_extraction(rows):
    """`rows` are {resume_id, input_type, layout, counts: {field: (TP, FP, FN)}}."""
    fields = {f: scores(add(r["counts"][f] for r in rows)) for f in FIELDS}
    f1 = [s["f1"] for s in fields.values() if s["f1"] is not None]
    result = {
        "n_resumes": len(rows), "fields": fields,
        "micro": scores(add(c for r in rows for c in r["counts"].values())), "macro_f1": ratio(sum(f1), len(f1)),
    }
    for group in ("input_type", "layout"):
        result[f"micro_by_{group}"] = {
            value: {"n_resumes": len(part)} | scores(add(c for r in part for c in r["counts"].values()))
            for value in sorted({r[group] for r in rows}) for part in [[r for r in rows if r[group] == value]]
        }
    return result


# --- Retrieval ---

def covers(text, quote):
    """Whether `quote` is in `text`. A long quote may have a few misread letters, but no other digits."""
    text, quote = _flatten(text)[0], _flatten(quote)[0]
    if quote in text:
        return bool(quote)
    if len(quote) < 12:
        return False
    digits = re.findall(r"\d", quote)
    windows = (text[i : i + len(quote)] for i in range(max(1, len(text) - len(quote) + 1)))
    return any(
        re.findall(r"\d", w) == digits and SequenceMatcher(None, w, quote, autojunk=False).ratio() >= 0.85 for w in windows
    )


def has_evidence(chunk, evidence):
    if chunk["resume_id"] != evidence["resume_id"]:
        return False
    quotes = [s["quote"] for s in chunk["sources"] if s["page"] == evidence["page"]]
    return bool(quotes) and any(covers(text, evidence["quote"]) for text in [*quotes, chunk["text"]])


def evidence_ranks(gold, chunks, vectors):
    """For each piece of labelled evidence, the rank of the first chunk that has it, or None."""
    ranking = [chunk for _, chunk in index.search(gold["question"], chunks, vectors, k=len(chunks))]
    return [next((n for n, c in enumerate(ranking, 1) if has_evidence(c, e)), None) for e in gold["evidence"]]


def score_retrieval(all_ranks):
    """`all_ranks` has the result of `evidence_ranks` for each answerable question."""
    result = {"n_questions": len(all_ranks)}
    for k in KS:
        found = [sum(r is not None and r <= k for r in ranks) / len(ranks) for ranks in all_ranks]
        result[f"recall@{k}"] = ratio(sum(found), len(found))
    first = [min((r for r in ranks if r), default=None) for ranks in all_ranks]
    return result | {"mrr": ratio(sum(1 / r for r in first if r), len(first))}


# --- Question answering ---

def expected_items(gold):
    return gold["answer"] if isinstance(gold["answer"], list) else [gold["answer"]]


def is_about_people(gold, names):
    return all(item in names.values() for item in expected_items(gold))


def matches_by_code(gold, result, names):
    """Correctness without an LLM. It cannot see extra items in a list, unless the items are candidates."""
    text = result["answer"]
    if is_about_people(gold, names):
        return set(result["resume_ids"]) == set(gold["resume_ids"])
    if gold["type"] in ("number", "percent"):
        return gold["answer"] in [float(n) for n in re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d{3})", "", text))]
    if gold["type"] == "date":
        dates = re.findall(r"\d{4}-\d\d(?:-\d\d)?|\d\d?/\d{4}|[^\W\d]+ \d{4}|\d{4}", text)
        return parse(gold["answer"], TODAY) in [parse(d, TODAY) for d in dates]
    if gold["type"] == "string":
        return any(contains(text, value) for value in [gold["answer"], *gold["alias"]])
    return all(contains(text, item) for item in gold["answer"])


def expected_text(gold):
    text = ", ".join(map(str, expected_items(gold))) + ("%" if gold["type"] == "percent" else "")
    return text + (f" (also accepted: {', '.join(gold['alias'])})" if gold["alias"] else "")


def judge(question, expected, answer):
    """{reason, correct} from the LLM, or None if it failed."""
    content = f"Question: {question}\nExpected answer: {expected}\n<answer>\n{answer}\n</answer>"
    messages = [
        {"role": "system", "content": JUDGE_PROMPT.read_text(encoding="utf-8")}, {"role": "user", "content": content}
    ]
    try:
        return llm.ask_json(messages, _object(reason={"type": "string"}, correct={"type": "boolean"}))
    except llm.LLMError:
        return None


def supports(citation, evidence):
    """Same resume and page, and the citation contains the evidence or one of its lines is part of it.

    It is also enough that both share at least 4 words in a row that are half of the evidence, because a
    citation ends where the line on the page ends. All numbers of the evidence still have to be there.
    All words of the evidence in another order also count: a date that wraps has other cells in between.
    """
    if (citation["resume_id"], citation["page"]) != (evidence["resume_id"], evidence["page"]):
        return False
    if _words(evidence["quote"]) <= _words(citation["quote"]):
        return True
    lines = [line for line in citation["quote"].split("\n") if len(_flatten(line)[0]) >= 8]
    if covers(citation["quote"], evidence["quote"]) or any(covers(evidence["quote"], line) for line in lines):
        return True
    cited, wanted = ([_flatten(w)[0] for w in text.split()] for text in (citation["quote"], evidence["quote"]))
    shared = SequenceMatcher(None, cited, wanted, autojunk=False).find_longest_match().size
    numbers = [set(re.findall(r"\d+", text)) for text in (evidence["quote"], citation["quote"])]
    return shared >= max(4, len(wanted) / 2) and numbers[0] <= numbers[1]


def is_right_citation(citation, gold, names):
    """It supports labelled evidence, or states the answer itself on a page with labelled evidence."""
    if any(supports(citation, e) for e in gold["evidence"]):
        return True
    return (
        gold["type"] in ("string", "list") and not is_about_people(gold, names)
        and any((citation["resume_id"], citation["page"]) == (e["resume_id"], e["page"]) for e in gold["evidence"])
        and any(contains(citation["quote"], item) for item in expected_items(gold) + gold["alias"])
    )


def grade(gold, result, names):
    """Everything about one answer that the metrics need."""
    row = {k: gold[k] for k in ("id", "split", "category", "question", "answerable")}
    row |= {"expected": expected_text(gold) if gold["answerable"] else None, "expected_ids": gold["resume_ids"]}
    row |= {k: result[k] for k in ("answer", "resume_ids", "citations", "error")}
    row |= {"refused": not result["answerable"] and not result["error"], "judge": None}
    if gold["answerable"]:
        row |= {"correct_by_code": False, "correct_by_judge": False}
        if result["answerable"]:
            row["judge"] = judge(gold["question"], row["expected"], result["answer"])
            row["correct_by_judge"] = bool(row["judge"] and row["judge"]["correct"])
            row["correct_by_code"] = matches_by_code(gold, result, names)
        row["right_citations"] = [is_right_citation(c, gold, names) for c in result["citations"]]
        row["evidence_cited"] = [any(supports(c, e) for c in result["citations"]) for e in gold["evidence"]]
    return row


def score_qa(rows):
    """`rows` are the results of `grade`."""
    answerable = [r for r in rows if r["answerable"]]
    unanswerable = [r for r in rows if not r["answerable"]]
    citations = [right for r in answerable for right in r["right_citations"]]
    evidence = [cited for r in answerable for cited in r["evidence_cited"]]
    return {
        "n_answerable": len(answerable), "n_unanswerable": len(unanswerable),
        "n_errors": sum(bool(r["error"]) for r in rows),
        "n_judge_failures": sum(r["judge"] is None and not r["refused"] and not r["error"] for r in answerable),
        "correctness_judge": ratio(sum(r["correct_by_judge"] for r in answerable), len(answerable)),
        "correctness_code": ratio(sum(r["correct_by_code"] for r in answerable), len(answerable)),
        "citation_accuracy": ratio(sum(citations), len(citations)), "n_citations": len(citations),
        "citation_recall": ratio(sum(evidence), len(evidence)), "n_evidence": len(evidence),
        "correct_refusal_rate": ratio(sum(r["refused"] for r in unanswerable), len(unanswerable)),
        "wrong_refusal_rate": ratio(sum(r["refused"] for r in answerable), len(answerable)),
    }


def validate_judge(items):
    """Agreement of the judge with a person on the answers in judge_human.jsonl that have a grade."""
    items = [i for i in items if isinstance(i.get("human"), bool)]
    verdicts = [judge(i["question"], i["expected"], i["answer"]) for i in items]
    pairs = [(i["human"], bool(v and v["correct"])) for i, v in zip(items, verdicts)]
    return {
        "n_graded_by_hand": len(items), "agreement": ratio(sum(h == j for h, j in pairs), len(pairs)),
        "judge_too_lenient": sum(j and not h for h, j in pairs), "judge_too_strict": sum(h and not j for h, j in pairs),
        "disagreements": [i["id"] for i, (h, j) in zip(items, pairs) if h != j],
    }


# --- The command ---

def read_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run(labels_dir, output_path, split=None):
    """Returns the exit code. Without `split`, dev and test are both scored, separately."""
    labels_dir = Path(labels_dir)
    try:
        resumes = json.loads((labels_dir / "ie_gold.json").read_text(encoding="utf-8"))
        questions = read_lines(labels_dir / "qa_gold.jsonl")
        human = labels_dir / "judge_human.jsonl"
        graded = read_lines(human) if human.exists() else []
    except (OSError, ValueError) as e:
        print(f"Cannot read the labels: {e}", file=sys.stderr)
        return 1
    names = {r["resume_id"]: r["fields"]["name"] for r in resumes}
    splits = [split] if split else ["dev", "test"]
    resumes = [r for r in resumes if r["done"] and r["split"] in splits]
    questions = [q for q in questions if q["done"] and q["split"] in splits]
    files = find_resumes(RESUMES)
    missing = {r["resume_id"] for r in resumes} - files.keys()
    if missing:
        print(f"Not in {RESUMES}: {', '.join(sorted(missing))}", file=sys.stderr)
        return 1

    try:
        extraction, fallbacks = [], []
        for n, gold in enumerate(resumes, 1):
            path = files[gold["resume_id"]]
            predicted, problem = extract_one(path)[2:]
            if problem:
                fallbacks.append(gold["resume_id"])
            expected = gold["fields"]
            counts = {
                f: (compare_entries if f in ENTRIES else compare)(f, predicted[f], expected[f]) for f in FIELDS
            }
            extraction.append({
                "resume_id": gold["resume_id"], "split": gold["split"], "problem": problem,
                "input_type": path.parts[-3], "layout": path.parts[-2], "counts": counts,
                "mistakes": {f: {"expected": expected[f], "predicted": predicted[f]} for f, c in counts.items() if c[1] or c[2]},
            })
            print(f"extract [{n}/{len(resumes)}] {gold['resume_id']}{': FALLBACK, ' + problem if problem else ''}", flush=True)
        if index.build(RESUMES, EVAL_STORE / "index"):
            return 1
        chunks, vectors, candidates = index.load(EVAL_STORE / "index")
        corpus, rows = Corpus(chunks, vectors, candidates, TODAY), []
        for n, gold in enumerate(questions, 1):
            result = answer_one(gold["question"], corpus)
            row = grade(gold, result, names)
            row["evidence_ranks"] = evidence_ranks(gold, chunks, vectors)
            rows.append(row | {"steps": result["steps"]})
            print(f"ask [{n}/{len(questions)}] {gold['id']}{': ERROR, ' + row['error'] if row['error'] else ''}", flush=True)
        validation = validate_judge(graded)
    except (llm.LLMSetupError, ModelError) as e:
        print(e, file=sys.stderr)
        return 1
    write_json(EVAL_STORE / "details.json", {"extraction": extraction, "questions": rows})
    if llm.is_down():
        print("The LLM server stopped answering, so no metrics were written. Run the command again to finish.", file=sys.stderr)
        return 1

    metrics = {"model": env("LLM_MODEL"), "today": "{}-{:02}".format(*TODAY), "extraction_fallbacks": fallbacks}
    for name in splits:
        part = [r for r in rows if r["split"] == name]
        metrics[name] = {
            "extraction": score_extraction([r for r in extraction if r["split"] == name]),
            "retrieval": score_retrieval([r["evidence_ranks"] for r in part if r["answerable"]]),
            "qa": score_qa(part),
        }
    metrics["judge_validation"] = validation
    metrics["llm_usage_of_this_run"] = {k: round(v, 1) for k, v in sorted(llm.STATS.items())}
    write_json(Path(output_path), metrics)
    print_summary(metrics, splits)
    print(f"\nAll metrics: {output_path}. Every answer and mistake: {EVAL_STORE / 'details.json'}")
    return 0


def print_summary(metrics, splits):
    for name in splits:
        ie, retrieval, qa = (metrics[name][k] for k in ("extraction", "retrieval", "qa"))
        print(f"\n{name}: {ie['n_resumes']} resumes, {qa['n_answerable']} answerable and {qa['n_unanswerable']} unanswerable questions")
        for field, s in [*ie["fields"].items(), ("micro", ie["micro"])]:
            print(f"  {field:15} P {s['precision'] or 0:.3f}  R {s['recall'] or 0:.3f}  F1 {s['f1'] or 0:.3f}")
        print("  " + "  ".join(f"{k} {v}" for k, v in retrieval.items()))
        print("\n".join(f"  {k} {v}" for k, v in qa.items() if not k.startswith("n_")))
    validation = metrics["judge_validation"]
    print(f"\njudge: agreement {validation['agreement']} on {validation['n_graded_by_hand']} answers graded by hand")
    if validation["n_graded_by_hand"] < MIN_HUMAN_GRADES:
        print(f"warning: the judge is not validated yet; grade at least {MIN_HUMAN_GRADES} answers in judge_human.jsonl", file=sys.stderr)
