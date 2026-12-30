"""Chunks, sources and input folders of `index`, without a real LLM or embedding model."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from ris import extract, index, llm
from ris.embed import Vectors

EMPTY = {
    "name": None, "email": None, "phone": None, "location": None,
    "education": [], "experience": [], "skills": [], "projects": [], "certifications": [], "languages": [],
}


def job(title, company, start, end, description=None):
    return {"title": title, "company": company, "start_date": start, "end_date": end, "description": description}


def fake_vectors(dense, sparse):
    """`sparse` is one {token: weight} per text."""
    entries = [(row, token, weight) for row, tokens in enumerate(sparse) for token, weight in tokens.items()]
    rows, tokens, weights = (np.array(column) for column in zip(*entries))
    return Vectors(np.array(dense, np.float32), rows, tokens, weights)


def find(items, field):
    return [i for i in items if i["field"] == field]


class ChunkTest(unittest.TestCase):
    def test_table_cells_that_wrap(self):
        """As in resume_026: the date and the company are both broken over the same two lines."""
        page = (
            "Security Engineer — Liepkalns Tech May 2011 - Jul 2014\nBuilt intrusion detection tooling.\n"
            "Security Officer — Smilsu Network Jan 2007 - May\nGuardians 2011\nRiga, Latvia\nOwned the audit policy."
        )
        jobs = [
            job("Security Engineer", "Liepkalns Tech", "May 2011", "Jul 2014", "Built intrusion detection tooling."),
            job("Security Officer", "Smilsu Network Guardians", "Jan 2007", "May 2011", "Owned the audit policy."),
        ]
        chunks, row, missing = index.index_resume("cv", EMPTY | {"experience": jobs}, [page])
        self.assertEqual(missing, [])
        self.assertEqual(row["items"][1]["quote"], "Security Officer — Smilsu Network Jan 2007 - May\nGuardians 2011")
        self.assertIn("Riga, Latvia", chunks[1]["text"])  # not in the JSON, but between lines of the entry
        self.assertEqual(len(chunks), 2)

    def test_entry_on_two_pages(self):
        jobs = [job("Data Analyst", "Acme", "2019", "2022", "Wrote the weekly sales reports.")]
        pages = ["Data Analyst, Acme 2019 - 2022", "Wrote the weekly\nsales reports."]
        (chunk,), _, _ = index.index_resume("cv", EMPTY | {"experience": jobs}, pages)
        self.assertEqual([s["page"] for s in chunk["sources"]], [1, 2])

    def test_short_values_match_whole_words(self):
        resume = EMPTY | {"skills": ["C", "C++", "Java"]}
        _, row, missing = index.index_resume("cv", resume, ["Cloud and JavaScript\nC++\nC"])
        self.assertEqual([i["quote"] for i in row["items"]], ["C", "C++", None])
        self.assertEqual(missing, ["Java"])

    def test_name_is_not_taken_from_the_email(self):
        resume = EMPTY | {"name": "Jane Roe", "email": "jane.roe@example.com"}
        _, row, _ = index.index_resume("cv", resume, ["jane.roe@example.com\nJane Roe"])
        self.assertEqual(find(row["items"], "name")[0]["quote"], "Jane Roe")

    def test_text_without_a_field_is_kept(self):
        page = "Jane Roe\nSkills\nSQL\nLanguages\nFrench (B2)\nVolunteering\nCoaches a robotics team of local students every week."
        resume = EMPTY | {"name": "Jane Roe", "skills": ["SQL"], "languages": ["French"]}
        chunks, _, _ = index.index_resume("cv", resume, [page])
        texts = {c["kind"]: c["text"] for c in chunks}
        self.assertIn("French (B2)", texts["languages"])
        self.assertEqual(
            texts["other"], "Jane Roe | other\nVolunteering\nCoaches a robotics team of local students every week."
        )

    def test_failed_extraction_is_indexed_from_the_text(self):
        pages = ["\n".join(f"Line {n} tells something about the work of this person." for n in range(40))]
        chunks, row, _ = index.index_resume("cv", EMPTY, pages)
        self.assertEqual(row["items"], [])
        self.assertGreater(len(chunks), 1)
        self.assertEqual("\n".join(s["quote"] for c in chunks for s in c["sources"]), pages[0])


class SearchTest(unittest.TestCase):
    chunks = [{"resume_id": r, "text": t} for r, t in (("a", "near"), ("a", "both"), ("b", "word"), ("b", "none"))]
    vectors = fake_vectors([[1, 0], [0.8, 0.6], [0, 1], [-1, 0]], [{1: 0.5}, {7: 0.3}, {7: 0.9}, {1: 0.5}])

    def search(self, **options):
        with mock.patch.object(index, "embed", lambda texts: fake_vectors([[1, 0]], [{7: 1.0, 900: 1.0}])):
            return [chunk["text"] for _, chunk in index.search("query", self.chunks, self.vectors, **options)]

    def test_modes(self):
        self.assertEqual(self.search(mode="dense"), ["near", "both", "word", "none"])
        self.assertEqual(self.search(mode="sparse"), ["word", "both"])  # the others share no token
        self.assertEqual(set(self.search(k=2)), {"both", "word"})  # good in both rankings beats best in one

    def test_only_some_resumes(self):
        self.assertEqual(self.search(resume_ids={"b"}), ["word", "none"])


class BuildTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.input, self.index = self.dir / "in", self.dir / "index"
        self.input.mkdir()
        self.ask = mock.Mock(return_value=EMPTY | {"name": "From LLM"})
        for target, name, value in [
            (index, "MANIFEST", self.dir / "manifest.json"),
            (index, "embed", lambda texts: fake_vectors(np.eye(len(texts), 1024), [{5: 1.0}] * len(texts))),
            (index, "read_pages", lambda path: ("sha", ["Jane Roe\nSQL"])),
            (index, "cached_pages", lambda sha: ["Jane Roe\nSQL"]),
            (extract, "read_pages", lambda path: ("sha", ["From LLM\nSQL"])),
            (extract, "extract_raw", self.ask),
        ]:
            patcher = mock.patch.object(target, name, value)
            self.addCleanup(patcher.stop)
            patcher.start()

    def build(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = index.build(self.input, self.index)
        return code, {c["resume_id"]: c["name"] for c in index.load(self.index)[2]} if code == 0 else None

    def test_folder_with_resumes_and_json(self):
        (self.input / "raw.pdf").write_bytes(b"%PDF-1.7")
        (self.input / "both.pdf").write_bytes(b"%PDF-1.7")
        for name in ("both", "known", "unknown"):
            (self.input / f"{name}.json").write_text(json.dumps(EMPTY | {"name": "Jane Roe"}))
        (self.input / "expected.json").write_text("[1]")
        (self.dir / "manifest.json").write_text(json.dumps({"known": {"sha256": "sha", "path": "gone.pdf"}}))
        self.assertEqual(self.build(), (0, {"raw": "From LLM", "both": "Jane Roe", "known": "Jane Roe"}))
        self.assertEqual(self.ask.call_count, 1)

    def test_index_is_replaced(self):
        old = self.input / "old.pdf"
        old.write_bytes(b"%PDF-1.7")
        self.build()
        old.rename(self.input / "new.pdf")
        self.assertEqual(self.build(), (0, {"new": "From LLM"}))

    def test_failed_reply_and_nothing_to_index(self):
        self.assertEqual(self.build(), (1, None))
        (self.input / "cv.pdf").write_bytes(b"%PDF-1.7")
        self.ask.side_effect = llm.LLMError("no reply")
        self.assertEqual(self.build(), (0, {"cv": "From LLM"}))  # the first line stands in for the name
        self.ask.side_effect = llm.LLMSetupError("wrong key")
        self.assertEqual(self.build(), (1, None))


if __name__ == "__main__":
    unittest.main()
