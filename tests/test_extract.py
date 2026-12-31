"""Failure handling of `extract`, without a real LLM: python -m unittest discover tests"""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

from ris import extract, llm, read

PAGES = ["Jane Roe\njane.roe@example.com\n+1 (202) 555-0110\n2019 - 2022 Acme"]
GOOD = {
    "name": "Jane Roe", "email": "jane.roe@example.com", "phone": "+1 (202) 555-0110", "location": None,
    "education": [], "experience": [], "skills": ["SQL"], "projects": [], "certifications": [], "languages": [],
}


def answer(content, status=200, finish="stop"):
    response = mock.Mock(status_code=status, text="error text")
    response.json.return_value = {"choices": [{"message": {"content": content}, "finish_reason": finish}]}
    return response


class ExtractTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.input, self.output = self.dir / "in", self.dir / "out"
        self.input.mkdir()
        for target, name, value in [
            (llm, "CACHE", self.dir / "cache"),
            (extract, "MANIFEST", self.dir / "manifest.json"),
            (extract, "read_pages", lambda path: ("sha-" + path.stem, [PAGES[0] + path.stem])),
            (llm, "RETRY_WAITS", ()),
        ]:
            self.patch(mock.patch.object(target, name, value))
        self.post = self.patch(mock.patch.object(llm.requests, "post"))
        llm._State.connected, llm._State.unreachable, llm._State.extras = False, 0, True

    def patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def run_on(self, count):
        for n in range(count):
            (self.input / f"cv{n}.pdf").write_bytes(b"%PDF-1.7")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = extract.run(self.input, self.output)
        return code, [json.loads(p.read_text()) for p in sorted(self.output.glob("*.json"))]

    def test_good_reply_is_cached(self):
        self.post.return_value = answer(json.dumps(GOOD))
        self.assertEqual(self.run_on(1), (0, [GOOD]))
        self.assertEqual(self.run_on(1), (0, [GOOD]))
        self.assertEqual(self.post.call_count, 1)

    def test_invalid_reply_is_sent_back_once(self):
        self.post.side_effect = [answer('{"name": 5}'), answer(json.dumps(GOOD))]
        self.assertEqual(self.run_on(1), (0, [GOOD]))

    def test_endless_reply_is_asked_again_with_a_penalty(self):
        self.post.side_effect = [answer('{"skills": ["Docker", "Docker"', finish="length"), answer(json.dumps(GOOD))]
        self.assertEqual(self.run_on(1), (0, [GOOD]))
        self.assertGreater(self.post.call_args.kwargs["json"]["frequency_penalty"], 0)

    def test_two_invalid_replies_give_an_uncached_fallback(self):
        self.post.return_value = answer("sorry")
        code, (resume,) = self.run_on(1)
        self.assertEqual((code, resume["name"], resume["email"]), (0, None, "jane.roe@example.com"))
        self.assertEqual(resume["phone"], "+1 (202) 555-0110")
        self.assertFalse((self.dir / "cache").exists())

    def test_first_call_cannot_connect(self):
        self.post.side_effect = requests.ConnectionError()
        self.assertEqual(self.run_on(3), (1, []))

    def test_wrong_key(self):
        self.post.return_value = answer("", status=401)
        self.assertEqual(self.run_on(3), (1, []))

    def test_server_dies_midway(self):
        self.post.side_effect = [answer(json.dumps(GOOD))] + [requests.ConnectionError()] * 5
        code, resumes = self.run_on(9)
        self.assertEqual((code, len(resumes)), (1, 9))
        self.assertEqual([r["name"] for r in resumes], ["Jane Roe"] + [None] * 8)

    def test_server_without_the_extra_options(self):
        self.post.side_effect = [answer("", status=400), answer(json.dumps(GOOD))]
        self.assertEqual(self.run_on(1), (0, [GOOD]))
        self.assertNotIn("response_format", self.post.call_args.kwargs["json"])

    def test_invented_contacts_are_replaced(self):
        fixed = extract.check_contacts(GOOD | {"email": "x@y.com", "phone": "+1 999 999 9999"}, PAGES)
        self.assertEqual((fixed["email"], fixed["phone"]), (GOOD["email"], GOOD["phone"]))
        self.assertIsNone(extract.find_phone("01/2020 - 03/2022"))

    def test_same_file_names_get_different_ids(self):
        for name in ("a/cv.pdf", "b/cv.pdf", "b/cv.png", "b/one.pdf", "b/expected.json"):
            path = self.input / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"\x89PNG\r\n\x1a\n" if name.endswith("png") else b"{}" if "json" in name else b"%PDF-1.7")
        with contextlib.redirect_stderr(io.StringIO()):
            ids = set(read.find_resumes(self.input))
        self.assertEqual(ids, {"a_cv_pdf", "b_cv_pdf", "cv_png", "one"})


if __name__ == "__main__":
    unittest.main()
