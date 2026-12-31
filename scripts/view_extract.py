"""Show each resume next to its page text and extracted JSON: python scripts/view_extract.py

Writes .store/view.html, a single file to open in a browser. On scans and images it draws the lines
that the OCR found and the regions of the layout model. The first run needs a few seconds per page
for this; the positions are then kept in .store/boxes. Resumes of the test split are left out unless
--test is given, so that looking at results does not influence the prompt.
"""
import argparse
import base64
import io
import json
import sys
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ris.config import STORE  # noqa: E402
from ris.extract import check_contacts, extract_raw  # noqa: E402
from ris.read import VERSION, find_resumes, group_lines, load_pages, ocr_lines, order_lines  # noqa: E402
from ris.read import read_pages, region_of, straighten  # noqa: E402

WIDTH = 1000  # pixels of a page image


def show_pages(path, sha, texts):
    """[{src, ocr}]: the image of each page and, if the page went through OCR, what it found."""
    saved = STORE / "boxes" / f"{sha}-{VERSION}.json"
    known = json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else {}
    shown = []
    for number, (_, image) in enumerate(load_pages(path)):
        if image is None:
            with pdfium.PdfDocument(path) as pdf:
                page = pdf[number]
                shown.append({"src": data_url(page.render(scale=WIDTH / page.get_width()).to_pil()), "ocr": None})
            continue
        if str(number) not in known:
            known[str(number)] = ocr_lines(image)
        angle, lines, regions = known[str(number)]
        if order_lines(lines, regions) != texts[number]:
            print(f"warning: {path.name}, page {number + 1}: the boxes do not give the text in the cache", file=sys.stderr)
        image = straighten(image, angle)
        shown.append({"src": data_url(image), "ocr": {"size": image.size, "angle": round(angle, 1)} | describe(lines, regions)})
    if known:
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(known, ensure_ascii=False), encoding="utf-8")
    return shown


def describe(lines, regions):
    """The regions and lines with the position of their group in the reading order, from 1."""
    order, shown = {}, []
    for group in filter(None, group_lines(lines, regions)):
        number = len(set(line["group"] for line in shown)) + 1
        for line in group:
            region = region_of(line, regions)
            if region is not None:
                order[region] = number
            shown.append({"box": line[:4], "text": line[4], "group": number, "loose": region is None})
    return {"lines": shown, "regions": [{"box": box[:4], "group": order.get(i)} for i, box in enumerate(regions)]}


def data_url(image):
    image = image.convert("RGB")
    image.thumbnail((WIDTH, WIDTH * 3))
    data = io.BytesIO()
    image.save(data, "JPEG", quality=70)
    return "data:image/jpeg;base64," + base64.b64encode(data.getvalue()).decode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/resumes")
    parser.add_argument("--test", action="store_true", help="also show the test split")
    args = parser.parse_args()
    gold = {e["resume_id"]: e for e in json.loads((ROOT / "labels/ie_gold.json").read_text(encoding="utf-8"))}
    rows = []
    for resume_id, path in sorted(find_resumes(args.input).items()):
        label = gold.get(resume_id)
        if label and label["split"] == "test" and not args.test:
            continue
        sha, pages = read_pages(path)
        rows.append({
            "id": resume_id,
            "kind": "/".join(path.resolve().parent.parts[-2:]),
            "images": show_pages(path, sha, pages),
            "pages": pages,
            "resume": check_contacts(extract_raw(pages), pages),
            "gold": label["fields"] if label else None,
        })
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    data = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
    target = STORE / "view.html"
    target.parent.mkdir(exist_ok=True)
    target.write_text(template.replace("/*DATA*/[]", data), encoding="utf-8")
    print(f"{len(rows)} resumes -> {target}")


if __name__ == "__main__":
    main()
