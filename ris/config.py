"""Paths and settings. Values in .env never override variables that are already set."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "data/resume.schema.json"
CACHE = ROOT / "cache"  # page texts and LLM replies, keyed by content hash
STORE = ROOT / ".store"  # manifest and index


def _load_env(path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.lstrip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


_load_env(ROOT / ".env")


def env(name, default=""):
    """An empty variable counts as unset."""
    return os.environ.get(name) or default
