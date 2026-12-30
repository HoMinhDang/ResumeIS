"""Check labels/ie_gold.json: python scripts/check_labels.py

Validates finished and draft entries against resume.schema.json and, when the source PDF
has a text layer, warns about values that do not appear in it (likely typos).
"""
import json
import re
import sys
from pathlib import Path

import pypdfium2
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent


def norm(s):
    return re.sub(r"[^\w@+.#]", "", s.replace("\ufffe", "").lower())


def source_text(path):
    if path.suffix.lower() != ".pdf":
        return ""
    return norm("".join(p.get_textpage().get_text_bounded() for p in pypdfium2.PdfDocument(path)))


def values(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from values(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from values(v, f"{path}[{i}]")
    elif isinstance(node, str):
        yield path, node


def main():
    labels = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "labels/ie_gold.json"
    try:
        entries = json.loads(labels.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        sys.exit(f"{labels}: JSON hỏng ở dòng {e.lineno}, cột {e.colno}: {e.msg}")
    schema = json.loads((ROOT / "resume.schema.json").read_text(encoding="utf-8"))
    for section in ("experience", "projects"):  # descriptions are extracted but not labelled
        item = schema["properties"][section]["items"]
        item["required"].remove("description")
        del item["properties"]["description"]
    validator = Draft202012Validator(schema)
    errors = done = 0
    for e in entries:
        rid = e["resume_id"]
        if e["done"]:
            done += 1
        elif e["fields"]["name"]:
            print(f"[chờ duyệt] {rid}: bản nháp, đọc lại rồi đổi done thành true")
        else:
            print(f"[chưa xong] {rid}")
            continue
        for err in validator.iter_errors(e["fields"]):
            errors += 1
            print(f"[LỖI]  {rid} {'.'.join(map(str, err.path)) or '(gốc)'}: {err.message[:160]}")
        text = source_text(ROOT / e["label_from"])
        if len(text) < 50:
            print(f"[tự soát] {rid}: file gốc là ảnh, không so tự động được")
        else:
            for path, v in values(e["fields"]):
                if norm(v) not in text:
                    print(f"[xem lại] {rid} {path}: không thấy {v!r} trong file gốc")
        empty = [k for k, v in e["fields"].items() if not v]
        if empty:
            print(f"[xem lại] {rid} để trống: {', '.join(empty)} (đúng nếu CV thật sự không có)")
    print(f"\nXong {done}/{len(entries)} CV, {errors} lỗi schema.")
    sys.exit(bool(errors))


if __name__ == "__main__":
    main()
