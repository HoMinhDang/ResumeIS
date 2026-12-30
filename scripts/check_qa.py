"""Check labels/qa_gold.jsonl: python scripts/check_qa.py

Validates the answer format of every question and, when the source PDF has a
text layer, that each evidence quote is on the cited page.
"""
import collections
import json
import re
import sys
from pathlib import Path

import pypdfium2

ROOT = Path(__file__).resolve().parent.parent
is_num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
FORMAT = {
    "string": lambda v: isinstance(v, str) and v.strip() == v != "",
    "number": is_num,
    "percent": is_num,
    "date": lambda v: isinstance(v, str) and re.fullmatch(r"\d{4}(-\d\d(-\d\d)?)?", v),
    "list": lambda v: isinstance(v, list) and v and len(set(map(str, v))) == len(v),
    "unanswerable": lambda v: v is None,
}
CATEGORIES = {"single", "multi", "comparison", "aggregation", "calculation", "multi_hop", "negation", "jd", "unanswerable"}


def norm(s):
    return re.sub(r"[^\w@+.#%]", "", s.replace("\ufffe", "").replace("\x02", "").lower())


def page_texts(resume_id):
    """Text of each page, from the print original for scans; None for images."""
    for pattern in (f"data/to_print/*/{resume_id}.pdf", f"data/resumes/*/*/{resume_id}.*"):
        for path in ROOT.glob(pattern):
            if path.suffix != ".pdf":
                return [None]
            pages = [norm(p.get_textpage().get_text_bounded()) for p in pypdfium2.PdfDocument(path)]
            return [t if len(t) >= 50 else None for t in pages]
    return []


def problems(q):
    if q["category"] not in CATEGORIES or q["split"] not in ("dev", "test"):
        yield "category hoặc split lạ"
    if q["type"] not in FORMAT or not FORMAT[q["type"]](q["answer"]):
        yield f"answer không đúng format của type {q['type']!r}"
    if q["answerable"] == (q["type"] == "unanswerable"):
        yield "answerable và type mâu thuẫn"
    if q["answerable"] and not (q["resume_ids"] and q["evidence"]):
        yield "thiếu resume_ids hoặc evidence"
    if not q["answerable"] and (q["resume_ids"] or q["evidence"] or not q.get("reason")):
        yield "câu không trả lời được: cần reason, và resume_ids/evidence rỗng"
    if not set(q["resume_ids"]) <= {e["resume_id"] for e in q["evidence"]}:
        yield "có người trong resume_ids mà không có evidence"
    for e in q["evidence"]:
        pages = page_texts(e["resume_id"])
        if not 1 <= e["page"] <= len(pages):
            yield f"{e['resume_id']} không có trang {e['page']}"
        elif pages[e["page"] - 1] is not None and norm(e["quote"]) not in pages[e["page"] - 1]:
            yield f"không thấy quote trên trang {e['page']} của {e['resume_id']}: {e['quote']!r}"


def main():
    lines = (ROOT / "labels/qa_gold.jsonl").read_text(encoding="utf-8").splitlines()
    questions = [json.loads(line) for line in lines if line.strip()]
    errors = 0
    if len({q["id"] for q in questions}) != len(questions):
        errors += 1
        print("[LỖI] có id bị trùng")
    for q in questions:
        for p in problems(q):
            errors += 1
            print(f"[LỖI] {q['id']}: {p}")
        manual = [e["resume_id"] for e in q["evidence"] if None in page_texts(e["resume_id"])]
        if manual:
            print(f"[tự soát] {q['id']}: {', '.join(dict.fromkeys(manual))} là ảnh, không so quote tự động được")
    for key in ("category", "type", "split"):
        print(key, dict(collections.Counter(q[key] for q in questions)))
    print(f"\nĐã duyệt {sum(q['done'] for q in questions)}/{len(questions)} câu, {errors} lỗi.")
    sys.exit(bool(errors))


if __name__ == "__main__":
    main()
