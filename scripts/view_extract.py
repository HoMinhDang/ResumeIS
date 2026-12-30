"""Show each resume next to its page text and extracted JSON: python scripts/view_extract.py

Writes .store/view.html, a single file to open in a browser. Resumes of the test split are left
out unless --test is given, so that looking at results does not influence the prompt.
"""
import argparse
import base64
import io
import json
import sys
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ris.config import STORE  # noqa: E402
from ris.extract import check_contacts, extract_raw  # noqa: E402
from ris.read import file_kind, find_resumes, read_pages  # noqa: E402

WIDTH = 1000  # pixels of a page image


def page_images(path):
    if file_kind(path) == "pdf":
        with pdfium.PdfDocument(path) as pdf:
            images = [page.render(scale=WIDTH / page.get_width()).to_pil() for page in pdf]
    else:
        with Image.open(path) as image:
            images = [ImageOps.exif_transpose(image)]
    urls = []
    for image in images:
        image = image.convert("RGB")
        image.thumbnail((WIDTH, WIDTH * 3))
        data = io.BytesIO()
        image.save(data, "JPEG", quality=70)
        urls.append("data:image/jpeg;base64," + base64.b64encode(data.getvalue()).decode())
    return urls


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
        _, pages = read_pages(path)
        rows.append({
            "id": resume_id,
            "kind": "/".join(path.resolve().parent.parts[-2:]),
            "images": page_images(path),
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
