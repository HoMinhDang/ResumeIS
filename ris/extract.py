"""Resume files -> one JSON file per resume, valid against data/resume.schema.json.

Two separate stages, so that an error can be traced to one of them:
  read_pages  file -> page texts      (cache/pages)
  ask_json    page texts -> raw JSON  (cache/llm)
Afterwards `check_contacts` corrects the raw JSON with plain code.
"""
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

from . import llm
from .config import SCHEMA_PATH, STORE
from .read import find_resumes, read_pages

PROMPT = Path(__file__).parent / "prompts/extract.txt"
MANIFEST = STORE / "manifest.json"
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"\+?\(?\d[\d ().\-/]{6,}\d")


@lru_cache(maxsize=None)
def load_schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def extract_raw(pages, use_cache=True):
    """The LLM's own answer, before any correction by code."""
    text = "\n".join(f"[PAGE {n}]\n{page}" for n, page in enumerate(pages, 1))
    schema = load_schema()
    system = PROMPT.read_text(encoding="utf-8") + json.dumps(schema, ensure_ascii=False)
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": f"<resume>\n{text}\n</resume>"},
    ]
    return llm.ask_json(messages, schema, use_cache)


def check_contacts(resume, pages):
    """Email and phone must occur in the resume; otherwise use what a regex finds, or null."""
    text = "\n".join(pages)
    fixed = dict(resume)
    if resume["email"] and _squash(resume["email"]) not in _squash(text):
        fixed["email"] = find_email(text)
    if resume["phone"] and _digits(resume["phone"]) not in _digits(text):
        fixed["phone"] = find_phone(text)
    return fixed


def fallback(pages):
    """A valid resume without the LLM: only email and phone."""
    text = "\n".join(pages)
    empty = {key: [] if spec["type"] == "array" else None for key, spec in load_schema()["properties"].items()}
    return empty | {"email": find_email(text), "phone": find_phone(text)}


def find_email(text):
    match = EMAIL.search(text)
    return match.group() if match else None


def find_phone(text):
    for match in PHONE.finditer(text):
        value = match.group()
        has_year = re.search(r"\b(19|20)\d\d\b", value)  # a date range, not a phone number
        if 8 <= len(re.sub(r"\D", "", value)) <= 15 and (value.startswith("+") or not has_year):
            return value
    return None


def _squash(text):
    return re.sub(r"\s", "", text).lower()


def _digits(text):
    """Drop what may stand between the digits of a phone number; letters still separate numbers."""
    return re.sub(r"[\s()+.\-\u2010-\u2015/]", "", text)


def extract_one(path):
    """(sha256, pages, resume, problem). With a problem, `resume` is the fallback."""
    sha, pages = None, []
    try:
        sha, pages = read_pages(path)
    except Exception as e:  # a damaged or locked file must not stop the other resumes
        return sha, pages, fallback(pages), f"cannot read the file: {e}"
    if not any(pages):
        return sha, pages, fallback(pages), "no text found"
    try:
        return sha, pages, check_contacts(extract_raw(pages), pages), None
    except llm.LLMError as e:
        return sha, pages, fallback(pages), str(e)


def run(input_dir, output_dir):
    """Returns the exit code. A resume that fails still gets a valid JSON file."""
    resumes = find_resumes(input_dir)
    if not resumes:
        print(f"No PDF, JPG or PNG file in {input_dir}", file=sys.stderr)
        return 1
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    failed = []
    for n, (resume_id, path) in enumerate(resumes.items(), 1):
        try:
            sha, pages, resume, problem = extract_one(path)
        except llm.LLMSetupError as e:
            print(e, file=sys.stderr)
            return 1
        if sha:
            manifest[resume_id] = {"sha256": sha, "path": str(path.resolve()), "pages": len(pages)}
        if problem:
            failed.append(resume_id)
        write_json(output_dir / f"{resume_id}.json", resume)
        print(f"[{n}/{len(resumes)}] {resume_id}: {'FALLBACK, ' + problem if problem else 'ok'}", flush=True)
    write_json(MANIFEST, manifest)
    print(f"{len(resumes) - len(failed)} extracted, {len(failed)} fallback{': ' if failed else ''}{', '.join(failed)}")
    if llm.is_down():
        print("The LLM server stopped answering. Run the command again to finish.", file=sys.stderr)
        return 1
    return 0


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
