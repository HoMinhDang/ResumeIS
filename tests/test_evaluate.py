"""Every metric on small examples whose result was worked out by hand."""
import unittest

from ris import evaluate as ev

NAMES = {"r1": "Ann Lee", "r2": "Bo Kim"}


def job(company, title="Engineer", start="2020", end="Present"):
    return {"company": company, "title": title, "start_date": start, "end_date": end, "description": None}


def gold(**more):
    base = {"id": "q", "split": "dev", "category": "single", "question": "?", "answerable": True, "type": "string",
            "answer": "Acme", "alias": [], "resume_ids": ["r1"],
            "evidence": [{"resume_id": "r1", "page": 1, "quote": "Engineer at Acme"}]}
    return base | more


class ExtractionTest(unittest.TestCase):
    def test_single_values(self):
        self.assertEqual(ev.compare("name", "ANN  LEE", "Ann Lee"), (1, 0, 0))
        self.assertEqual(ev.compare("phone", "+1 (202) 555", "+1-202-555"), (1, 0, 0))
        self.assertEqual(ev.compare("email", "a@b.co", "a@b.com"), (0, 1, 1))
        self.assertEqual(ev.compare("email", None, "a@b.com"), (0, 0, 1))
        self.assertEqual(ev.compare("email", "a@b.com", None), (0, 1, 0))
        self.assertEqual(ev.compare("email", None, None), (0, 0, 0))

    def test_dates(self):
        self.assertTrue(ev.equal("x.start_date", "Mar 2024", "2024-03"))
        self.assertTrue(ev.equal("x.end_date", "present", "Current"))
        self.assertFalse(ev.equal("x.end_date", "2024", "Mar 2024"))
        self.assertFalse(ev.equal("x.end_date", "Present", "Dec 2026"))

    def test_skills_as_a_set(self):
        self.assertEqual(ev.compare("skills", ["C#", "Kubernetis", "go"], ["Go", "Kubernetes", "C"]), (1, 2, 2))

    def test_a_misread_letter_is_allowed_outside_skills(self):
        self.assertTrue(ev.equal("certifications.name", "Kubernetis Administrator", "Kubernetes Administrator"))
        self.assertFalse(ev.equal("certifications.name", "Certified Developer 1", "Certified Developer 2"))

    def test_entries_are_paired_first(self):
        expected = [job("Acme", "Junior Engineer", "2018", "2020"), job("Acme", "Engineer")]
        self.assertEqual(ev.compare_entries("experience", expected[::-1], expected), (8, 0, 0))
        self.assertEqual(ev.compare_entries("experience", expected[:1], expected), (4, 0, 4))
        self.assertEqual(ev.compare_entries("experience", [job("Acme", end="2023")], [job("Acme")]), (3, 1, 1))
        self.assertEqual(ev.compare_entries("experience", [job("Zzz", "Cook")], [job("Acme")]), (0, 4, 4))

    def test_scores(self):
        s = ev.scores((3, 1, 2))
        self.assertEqual((s["precision"], s["recall"], s["f1"]), (0.75, 0.6, 0.6667))


class RetrievalTest(unittest.TestCase):
    def test_recall_and_mrr(self):
        result = ev.score_retrieval([[1, 4], [None], [2]])
        self.assertEqual((result["recall@1"], result["recall@3"], result["recall@5"]), (0.1667, 0.5, 0.6667))
        self.assertEqual(result["mrr"], 0.5)  # (1 + 0 + 1/2) / 3

    def test_evidence_needs_resume_page_and_quote(self):
        chunk = {"resume_id": "r1", "text": "Ann Lee | experience", "sources": [{"page": 1, "quote": "Engineer at\nAcme"}]}
        evidence = gold()["evidence"][0]
        self.assertTrue(ev.has_evidence(chunk, evidence))
        self.assertFalse(ev.has_evidence(chunk, evidence | {"page": 2}))
        self.assertFalse(ev.has_evidence(chunk, evidence | {"resume_id": "r2"}))

    def test_a_misread_letter_but_no_other_digit(self):
        self.assertTrue(ev.covers("Reduced stockouts by 29% througn reviews", "stockouts by 29% through reviews"))
        self.assertFalse(ev.covers("Jan 2023 - Present", "Jan 2025 - Present"))
        self.assertFalse(ev.covers("sensible", "Ansible"))


class QuestionTest(unittest.TestCase):
    def check(self, text, ids=(), **more):
        return ev.matches_by_code(gold(**more), {"answer": text, "resume_ids": list(ids)}, NAMES)

    def test_correctness_by_code(self):
        self.assertTrue(self.check("She works at ACME."))
        self.assertTrue(self.check("It rose by 1.3 points.", type="number", answer=1.3))
        self.assertFalse(self.check("There are 15.", type="number", answer=5))
        self.assertTrue(self.check("She left in June 2009.", type="date", answer="2009-06"))
        self.assertFalse(self.check("She left in 2009.", type="date", answer="2009-06"))
        self.assertFalse(self.check("Go", type="list", answer=["Go", "Rust"]))

    def test_people_are_compared_as_a_set(self):
        people = {"type": "list", "answer": ["Ann Lee"]}
        self.assertTrue(self.check("Ann", ["r1"], **people))
        self.assertFalse(self.check("Ann Lee, not Bo Kim", ["r1", "r2"], **people))

    def test_citations(self):
        cite = {"resume_id": "r1", "page": 1, "quote": "Engineer at Acme\n2020 - Present"}
        self.assertTrue(ev.is_right_citation(cite, gold(), NAMES))
        self.assertFalse(ev.is_right_citation(cite | {"page": 2}, gold(), NAMES))
        self.assertTrue(ev.is_right_citation(cite | {"quote": "At Acme since 2020"}, gold(), NAMES))
        self.assertFalse(ev.is_right_citation(cite | {"quote": "Ann Lee"}, gold(answer="Ann Lee"), NAMES))

    def test_a_date_that_wraps_in_a_citation(self):
        cite = {"resume_id": "r1", "page": 1, "quote": "Administrator – Tashkent Jan 2003 - Apr\nMainframe Bureau 2006"}
        evidence = {"resume_id": "r1", "page": 1, "quote": "Jan 2003 - Apr 2006"}
        self.assertTrue(ev.supports(cite, evidence))
        self.assertFalse(ev.supports(cite, evidence | {"quote": "Jan 2003 - Apr 2007"}))

    def test_a_citation_that_ends_with_the_line(self):
        cite = {"resume_id": "r1", "page": 1, "quote": "Built models of demand across fashion retail and energy"}
        evidence = {"resume_id": "r1", "page": 1, "quote": "demand across fashion retail and energy supply scenarios"}
        self.assertTrue(ev.supports(cite, evidence))
        self.assertFalse(ev.supports(cite | {"page": 2}, evidence))
        self.assertFalse(ev.supports(cite, evidence | {"quote": evidence["quote"] + " in 2024"}))
        self.assertFalse(ev.supports(cite | {"quote": "Built models across fashion and energy retail"}, evidence))

    def test_an_error_is_never_a_correct_refusal(self):
        failed = {"answer": "[ERROR]", "resume_ids": [], "citations": [], "answerable": False, "error": "timeout"}
        nobody = gold(answerable=False, type="unanswerable", answer=None, resume_ids=[], evidence=[])
        rows = [ev.grade(g, r, NAMES) for g in (nobody, gold()) for r in (failed, failed | {"error": None})]
        result = ev.score_qa(rows)
        self.assertEqual((result["correct_refusal_rate"], result["wrong_refusal_rate"]), (0.5, 0.5))
        self.assertEqual((result["correctness_judge"], result["citation_recall"], result["n_errors"]), (0, 0, 2))
        self.assertIsNone(result["citation_accuracy"])


if __name__ == "__main__":
    unittest.main()
