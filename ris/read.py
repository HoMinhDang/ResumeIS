"""File -> text of each page. No LLM here.

Text PDF pages keep their stored text layer and order. Scanned pages and images go through
OCR, and a layout model puts the recognised lines into reading order.
"""
import hashlib
import json
import logging
import math
import re
import statistics
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from PIL import Image, ImageOps

from .config import CACHE

VERSION = 3  # raise it when the output of this module changes, so cached pages are redone
MIN_TEXT = 50  # a PDF page with fewer characters than this is treated as a scan
DPI = 200
NEAR_ROW = 1.2  # how far, in line heights, a line outside every region may be from the row it belongs to
MIN_COLUMN = 8  # a region at least this many line heights wide is a text column, not a lone date
WATERMARKS = {"camscanner", "scanned with camscanner", "scanned by camscanner"}


def file_kind(path):
    """'pdf', 'image' or None, from the content and not from the file name."""
    with open(path, "rb") as f:
        head = f.read(1024)
    if b"%PDF-" in head:
        return "pdf"
    if head.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        return "image"
    return None


def find_resumes(folder, ignore=()):
    """{resume_id: path} of every resume below `folder`; other files are skipped with a warning,
    or silently if their extension is in `ignore`.

    The id is the file name without its extension. Files that share a name get the extension
    added, and if that is not enough, the whole relative path.
    """
    folder = Path(folder)
    names = {}
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        if file_kind(path) is None:
            if path.suffix.lower() in ignore:
                continue
            print(f"warning: skipped {path}: not a PDF, JPG or PNG", file=sys.stderr)
            continue
        extension = path.suffix[1:].lower()
        relative = "_".join(path.relative_to(folder).with_suffix("").parts)
        names[path] = [path.stem, f"{path.stem}_{extension}", f"{relative}_{extension}"]
    ids = {path: options[0] for path, options in names.items()}
    for level in (1, 2):
        count = Counter(ids.values())
        ids = {path: names[path][level] if count[i] > 1 else i for path, i in ids.items()}
    return {i: path for path, i in ids.items()}


def cached_pages(sha):
    """The pages of a file that was read before, or None."""
    cached = CACHE / "pages" / f"{sha}.json"
    if cached.exists():
        saved = json.loads(cached.read_text(encoding="utf-8"))
        if saved["version"] == VERSION:
            return saved["pages"]
    return None


def read_pages(path, use_cache=True):
    """Return (sha256, [text of page 1, text of page 2, ...])."""
    path = Path(path)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    pages = cached_pages(sha) if use_cache else None
    if pages is not None:
        return sha, pages
    pages = [text if image is None else order_lines(*ocr_lines(image)[1:]) for text, image in load_pages(path)]
    cached = CACHE / "pages" / f"{sha}.json"
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps({"version": VERSION, "pages": pages}, ensure_ascii=False), encoding="utf-8")
    return sha, pages


def load_pages(path):
    """Yield (stored text, None) for each page with a text layer, and (None, image) for a page that needs OCR."""
    if file_kind(path) != "pdf":
        with Image.open(path) as image:
            yield None, ImageOps.exif_transpose(image).convert("RGB")
        return
    with pdfium.PdfDocument(path) as pdf:
        for page in pdf:
            text = page.get_textpage().get_text_bounded().replace("\r\n", "\n")
            # pdfium marks a hyphen at the end of a line with one of these characters
            text = text.replace("\ufffe", "-").replace("\x02", "-").strip()
            if len(text) < MIN_TEXT or _is_scan_with_hidden_text(page):
                yield None, page.render(scale=DPI / 72).to_pil().convert("RGB")
            else:
                yield text, None


def _is_scan_with_hidden_text(page):
    """A scan with an embedded OCR layer: one large image, and all text drawn invisibly."""
    width, height = page.get_size()
    large_image = visible_text = False
    for obj in page.get_objects():
        if obj.type == pdfium_c.FPDF_PAGEOBJ_IMAGE:
            left, bottom, right, top = obj.get_bounds()
            large_image |= (right - left) * (top - bottom) > 0.5 * width * height
        elif obj.type == pdfium_c.FPDF_PAGEOBJ_TEXT:
            mode = pdfium_c.FPDFTextObj_GetTextRenderMode(obj.raw)
            visible_text |= mode != pdfium_c.FPDF_TEXTRENDERMODE_INVISIBLE
    return large_image and not visible_text


@lru_cache(maxsize=None)
def _engines():
    # imported here so that text PDFs do not pay for loading the models
    from rapid_layout import RapidLayout
    from rapidocr import RapidOCR

    logging.disable(logging.INFO)  # rapid_layout reports every model it loads
    return RapidOCR(params={"Global.log_level": "error"}), RapidLayout(model_type="pp_doc_layoutv3")


def ocr_lines(image):
    """(angle, lines, regions). A line is (left, top, right, bottom, text); a region is (left, top, right, bottom, label).

    Positions refer to `straighten(image, angle)`; the angle is 0 for a page that is straight enough.
    """
    ocr, layout = _engines()
    pixels = np.array(image)[:, :, ::-1]
    result = ocr(pixels)
    if result.txts is None:
        return 0, [], []
    angle = _skew(result.boxes)
    if abs(angle) > 0.5:
        pixels = np.array(straighten(image, angle))[:, :, ::-1]
        result = ocr(pixels)
        if result.txts is None:
            return angle, [], []
    else:
        angle = 0
    lines = []
    for box, text in zip(result.boxes, result.txts):
        if text.strip() and text.strip().lower() not in WATERMARKS:
            (left, top), (right, bottom) = box.min(axis=0), box.max(axis=0)
            lines.append((float(left), float(top), float(right), float(bottom), text.strip()))
    found = layout(pixels)
    return angle, lines, [(*map(float, box), label) for box, label in zip(found.boxes or [], found.class_names or [])]


def straighten(image, angle):
    return image.rotate(angle, expand=True, fillcolor="white", resample=Image.Resampling.BICUBIC) if angle else image


def _skew(boxes):
    """Median slope, in degrees, of the wide text lines."""
    angles = []
    for top_left, top_right, _, _ in boxes:
        dx, dy = top_right - top_left
        if dx > 200:
            angles.append(math.degrees(math.atan2(dy, dx)))
    return statistics.median(angles) if angles else 0.0


def order_lines(lines, regions):
    """Join OCR lines (left, top, right, bottom, text) following `regions` in reading order."""
    text = []
    for group in group_lines(lines, regions):
        table = [line for line in group if (i := region_of(line, regions)) is not None and regions[i][4:] == ("table",)]
        columns = _table_rows(table)
        if columns:  # the other lines of the group are not in the table, but above or below it
            top = min(line[1] for line in table)
            above, below = ([o for o in group if o not in table and (o[1] < top) == side] for side in (True, False))
            text += _rows(above) + columns + _rows(below)
        else:
            text += _rows(group)
    return "\n".join(text)


def region_of(line, regions):
    """The number of the smallest region that has the middle of the line, or None."""
    x, y = (line[0] + line[2]) / 2, (line[1] + line[3]) / 2
    inside = [i for i, (l, t, r, b, *_) in enumerate(regions) if l <= x <= r and t <= y <= b]
    size = lambda i: (regions[i][2] - regions[i][0]) * (regions[i][3] - regions[i][1])
    return min(inside, key=size, default=None)


def group_lines(lines, regions):
    """The lines of each region, in reading order. Lines outside every region join the group they belong to."""
    groups = [[] for _ in regions]
    loose = []
    for line in lines:
        region = region_of(line, regions)
        (loose if region is None else groups[region]).append(line)
    # ordinary lines of a column go first, so that the dates on their right find them in place
    for line in sorted(loose, key=lambda line: (not _starts_column(line, regions), line[1])):
        home = _home_group(line, groups, look_left=not _starts_column(line, regions))
        if home is None:
            groups.insert(0, [line])
        else:
            groups[home].append(line)
    return groups


def _starts_column(line, regions):
    """True for a line at the left edge of a text column."""
    height = line[3] - line[1]
    return any(abs(r[0] - line[0]) <= height and r[2] - r[0] >= MIN_COLUMN * height for r in regions)


def _home_group(line, groups, look_left):
    """The group that a line outside every region belongs to, or None.

    `look_left` is for short right-aligned texts, such as a date or a degree. They belong to the
    entry on their left, which can be up to a line higher or lower.
    """
    left, top, right, bottom = line[:4]
    beside, above = [], []
    for i, group in enumerate(groups):
        for other in group:
            offset = abs((top + bottom) - (other[1] + other[3])) / 2
            if (other[0] + other[2]) / 2 < left and offset <= NEAR_ROW * (bottom - top):
                beside.append((left - other[2], offset, i))  # the smallest gap is in the same column
            if other[1] <= top and other[0] < right and left < other[2]:
                above.append((top - other[1], abs(left - other[0]), i))
    nearest = look_left and beside or above
    return min(nearest)[2] if nearest else None


def _rows(lines):
    """Join lines that share a row, left to right."""
    rows = []
    for line in sorted(lines, key=lambda line: line[1] + line[3]):
        middle = (line[1] + line[3]) / 2
        if rows and rows[-1][-1][1] < middle < rows[-1][-1][3]:
            rows[-1].append(line)
        else:
            rows.append([line])
    return [" ".join(line[4] for line in sorted(row)) for row in rows]


def _table_rows(lines):
    """One row of text for each column of a table, such as "Analysis: FEA, Thermal analysis" or "Jira | Docker", or [].

    Only for tables with 3 or more columns of at least 2 lines. The layout model also calls an entry with its
    date on the right a table; that one has 2 columns and is read across, like ordinary text.
    """
    columns = []
    for line in sorted(lines):
        if columns and line[0] < max(other[2] for other in columns[-1]):
            columns[-1].append(line)
        else:
            columns.append([line])
    if len(columns) < 3 or min(map(len, columns)) < 2:
        return []
    return [_join_column(sorted(column, key=lambda line: line[1])) for column in columns]


def _join_column(lines):
    """A list with commas goes on in the next line; without commas, each line is a cell of its own."""
    cells = []
    for *_, text in lines:
        if cells and _is_list(cells[-1]):
            cells[-1] += " " + text
        else:
            cells.append(text)
    has_heading = len(cells) == 2 and _is_list(cells[1])
    return (": " if has_heading else " | ").join(cells)


def _is_list(text):
    return "," in re.sub(r"\(.*?\)", "", text)  # not the comma in "CI/CD (Gitlab, Jenkins)"
