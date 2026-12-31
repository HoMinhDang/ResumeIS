"""Names, career lengths, citations and the steps of the agent, without a real LLM or embedding model."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from ris import ask, index, llm
from ris.career import career, length, parse
from test_index import EMPTY, fake_vectors, job

TODAY = (2026, 12)


def dates(*pairs):
    return [{"start_date": a, "end_date": b} for a, b in pairs]


class CareerTest(unittest.TestCase):
    def test_date_formats(self):
        for text in ("Mar 2024", "March 2024", "2024-03", "03/2024", "2024-03-15", "15.03.2024"):
            self.assertEqual(parse(text, TODAY), (2024 * 12 + 2, True), text)
        self.assertEqual(parse("2024", TODAY), (2024 * 12 + 6, False))
        self.assertEqual(parse("Present", TODAY), (2026 * 12 + 11, True))
        self.assertIsNone(parse("n/a", TODAY))

    def test_overlapping_jobs_count_once(self):
        result = career(dates(("Jan 2020", "Jan 2022"), ("Jan 2021", "Jan 2023"), ("Jan 2025", "Present")), TODAY)
        self.assertEqual(length(result["months"], result["exact"]), "4 years 11 months")
        self.assertEqual((result["first"], result["latest"]), (0, [2]))

    def test_years_without_months(self):
        result = career(dates(("2019", "2022"), (None, "2015")), TODAY)
        self.assertEqual(length(*result["jobs"][0]), "about 3 years")
        self.assertIsNone(result["jobs"][1])
        self.assertEqual(result["latest"], [0])  # the last one to end, as none is ongoing


class NamesTest(unittest.TestCase):
    names = {"r1": "Maya Bennett", "r2": "Daniel Brooks", "r3": "Marcus Evans", "r4": "Marcus Wexley", "r5": "Grace Okafor"}

    def check(self, question, named, near=()):
        found, similar = ask.names_in(question, self.names)
        self.assertEqual((found, {i for _, i in similar}), (set(named), set(near)), question)

    def test_names(self):
        self.check("What is Maya's email?", ["r1"])
        self.check("what is maya bennett's email", ["r1"])
        self.check("Does Daniel Brooks know SQL?", ["r2"])
        self.check("Does Daniel Brown know SQL?", [], ["r2"])
        self.check("Where did Emma Brooks study?", [], ["r2"])
        self.check("Who is older, Marcus or Daniel Brooks?", ["r2", "r3", "r4"])
        self.check("How did Grace Okafor's First 90 Days project go?", ["r5"])
        self.check("Summarise r3.", ["r3"])
        self.check("Which candidates know Power BI?", [])


class ClosenessTest(unittest.TestCase):
    def test_misread_letters(self):
        self.assertEqual(ask.closeness("Senior Data Analyst, Acme", "Data Analyst"), 1)
        for text, value in (("Junlor Data Analyst, Acme", "Junior Data Analyst"), ("Cl/CD (Gitlab, Jenkins)", "CI/CD"),
                            ("Tirne tracking", "Time tracking"), ("2O19 - 2022", "2019")):
            self.assertTrue(ask.CLOSE <= ask.closeness(text, value) < 1, text)

    def test_ocr_errors_weigh_less_than_others(self):
        self.assertGreater(ask.word_closeness("engineerlng", "engineering"), ask.word_closeness("engineerang", "engineering"))

    def test_different_words(self):
        for text, value in (("Senior Machine Learning Engineer", "Junior Machine Learning Engineer"), ("C++", "C"),
                            ("JavaScript", "Java"), ("NoSql", "Sql"), ("MySQL", "Sql"), (".NET 7", ".NET 6"), ("2021", "2020"),
                            ("Quillhaven Intelligence", "Quillhaven Interactive"), ("Scala", "Scale"), ("Sol", "Sql")):
            self.assertEqual(ask.closeness(text, value), 0, text)

    def test_misread_name(self):
        names = {"r1": "leva Skuja", "r2": "Daniel Brooks"}
        self.assertEqual(ask.names_in("What salary does Ieva Skuja expect?", names), ({"r1"}, []))
        self.assertEqual(ask.names_in("Where did Daniel Brown study?", names)[0], set())


class OriginalLinesTest(unittest.TestCase):
    def lines(self, quote, *lines, numbers=None):
        source = {"page": 2, "quote": "\n".join(lines), "lines": numbers or list(range(len(lines)))}
        return ask._quote({number: line for _, number, line in ask.original_lines(quote, [source])})

    def test_entry_in_another_order(self):
        page = ("Northbridge Clinical Trials Edinburgh, UK", "Clinical Research Coordinator 2019-2022", "Ran studies.")
        quote = "Clinical Research Coordinator, Northbridge Clinical Trials (2019 – 2022)"
        self.assertEqual(self.lines(quote, *page), "\n".join(page[:2]))
        self.assertEqual(self.lines(quote.replace("2022", "2023"), *page), "")  # a wrong number

    def test_label_that_the_index_added(self):
        self.assertEqual(self.lines("email: a@b.org", "Jane Roe", "Riga a@b.org"), "Riga a@b.org")

    def test_list_with_other_lines_between(self):
        self.assertEqual(self.lines("English, Dutch\nFluent", "English", "Fluent", "Dutch"), "English\nFluent\nDutch")
        self.assertEqual(self.lines("SQL, Excel", "SQL", "Rust", "Excel"), "SQL\n…\nExcel")

    def test_lines_that_are_not_neighbours_have_a_mark(self):
        self.assertEqual(self.lines("Acme 2020", "Acme", "2020", numbers=[3, 7]), "Acme\n…\n2020")

    def test_invented_text(self):
        self.assertEqual(self.lines("Managed a team of engineers", "Managed the weekly sales reports."), "")


def step(tool, **options):
    return {"thought": "", "action": {"tool": tool} | options}


def final(answer="Yes.", answerable=True, people=(), citations=()):
    return step("answer", answer=answer, answerable=answerable, resume_ids=list(people),
                citations=[{"evidence": e, "quote": q} for e, q in citations])


def verdict(*claims):
    """What the check of the finished answer says: (claim, numbers of the citations that prove it, kind of claim)."""
    return {"claims": [
        {"claim": text, "kind": kind[0] if kind else ask.KINDS[0], "quotes_say": "", "same": bool(numbers), "citations": list(numbers)}
        for text, numbers, *kind in claims
    ]}


def conditions(*rows, min_years=None, max_years=None, sort_by=None):
    return step("find_candidates", min_years=min_years, max_years=max_years, sort_by=sort_by,
                conditions=[{"field": f, "values": v, "exclude": x} for f, v, x in rows])


class AgentTest(unittest.TestCase):
    def setUp(self):
        people = {
            "r1": ("Jane Roe", ["SQL", "C++"], job("Data Analyst", "Acme", "Jan 2020", "Present", "Led 7 people.")),
            "r2": ("John Poe", ["Docker", "C"], job("Data Analyst", "Initech", "2024", "2025", "Wrote reports.")),
        }
        chunks, rows = [], []
        for resume_id, (name, skills, work) in people.items():
            page = [name, f"{work['title']}, {work['company']}", f"{work['start_date']} - {work['end_date']}",
                    work["description"], *skills]
            resume = EMPTY | {"name": name, "skills": skills, "experience": [work]}
            new, row, _ = index.index_resume(resume_id, resume, ["\n".join(page)])
            chunks += new
            rows.append(row)
        vectors = fake_vectors(np.eye(len(chunks), 1024), [{5: 1.0}] * len(chunks))
        self.corpus = ask.Corpus(chunks, vectors, rows, TODAY)
        patcher = mock.patch.object(index, "embed", lambda texts: fake_vectors(np.eye(1, 1024), [{5: 1.0}]))
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_steps(self, question, *steps):
        """(result, texts that the LLM received)."""
        with mock.patch.object(llm, "ask_json", side_effect=list(steps)) as called:
            result = ask.answer_one(question, self.corpus)
        self.assertEqual(called.call_count, len(steps))
        return result, [m["content"] for m in called.call_args.args[0] if m["role"] == "user"]

    def found(self, action):
        text = ask.Agent("q", self.corpus)._find_candidates(**{k: v for k, v in action["action"].items() if k != "tool"})
        return [i for i in ("r1", "r2") if f"({i})" in text]

    def test_find_candidates(self):
        self.assertEqual(self.found(conditions(("skill", ["C"], False))), ["r2"])  # not C++
        self.assertEqual(self.found(conditions(("skill", ["sql", "docker"], False))), ["r1", "r2"])
        self.assertEqual(self.found(conditions(("job", ["Data Analyst"], False), ("skill", ["Docker"], True))), ["r1"])
        self.assertEqual(self.found(conditions(("current_job", ["Analyst"], False))), ["r1"])
        self.assertEqual(self.found(conditions(("latest_job", ["2025"], False))), ["r2"])
        self.assertEqual(self.found(conditions(("text", ["7 people"], False))), ["r1"])
        self.assertEqual(self.found(conditions(min_years=5)), ["r1"])
        self.assertEqual(self.found(conditions(max_years=5)), ["r2"])

    def test_close_match_is_marked(self):
        action = {k: v for k, v in conditions(("job", ["Data Ana1yst"], False), ("skill", ["Docker"], False))["action"].items() if k != "tool"}
        text = ask.Agent("q", self.corpus)._find_candidates(**action)
        self.assertIn("John Poe (r2), close match 0.9", text)
        self.assertNotIn("(r1)", text)
        self.assertNotIn("close match", ask.Agent("q", self.corpus)._find_candidates(
            **{k: v for k, v in conditions(("job", ["Data Analyst"], False))["action"].items() if k != "tool"}))

    def test_answer_with_citation(self):
        result, _ = self.run_steps(
            "Who knows Docker?", conditions(("skill", ["Docker"], False)), final(people=["r2"], citations=[("E1", "Docker")]),
            verdict(("John Poe knows Docker", [1])),
        )
        self.assertEqual(result["citations"], [{"resume_id": "r2", "page": 1, "quote": "Docker"}])
        self.assertEqual((result["answerable"], result["resume_ids"]), (True, ["r2"]))

    def test_calculated_length_can_be_quoted(self):
        for quote in ("(length: 6 years 11 months)", "Data Analyst, Acme (Jan 2020 – Present)\n(length: 6 years 11 months)"):
            result, texts = self.run_steps("How long has Jane Roe been at Acme?", step("get_profile", people=["r1"]),
                                           final(people=["r1"], citations=[("E2", quote)]),
                                           verdict(("6 years 11 months", [1])))
            self.assertIn("6 years 11 months", texts[0])  # the check sees the calculated length too
            self.assertEqual([c["quote"] for c in result["citations"]], ["Data Analyst, Acme\nJan 2020 - Present"])

    def test_evidence_is_chosen_before_the_answer_is_written(self):
        order = list(ask.ANSWER["properties"])
        self.assertLess(order.index("citations"), order.index("answer"))

    def test_check_drops_citations_that_prove_nothing(self):
        cited = final(people=["r2"], citations=[("E1", "Docker"), ("E2", "Data Analyst, Initech")])
        look = conditions(("skill", ["Docker"], False), ("job", ["Initech"], False))
        for claims, left in (([("knows Docker", [1])], 1), ([], 2)):  # without any claim, nothing is dropped
            result, _ = self.run_steps("Who knows Docker?", look, cited, verdict(*claims))
            self.assertEqual(len(result["citations"]), left)

    def test_unproven_claim_goes_back_once(self):
        look = conditions(("skill", ["Docker"], False))
        guess = final("John Poe used Docker for 9 years.", people=["r2"], citations=[("E1", "Docker")])
        unproven = verdict(("used Docker for 9 years", []))
        result, _ = self.run_steps("How long has John Poe used Docker?", look, guess, unproven, final("Not stated.", False))
        self.assertFalse(result["answerable"])
        result, _ = self.run_steps("How long has John Poe used Docker?", look, guess, unproven, guess, unproven)
        self.assertEqual((result["answerable"], result["answer"]), (False, ask.NOT_SUPPORTED))

    def test_failed_check_keeps_the_answer(self):
        steps = [conditions(("skill", ["Docker"], False)), final(people=["r2"], citations=[("E1", "Docker")]), llm.LLMError("x")]
        with mock.patch.object(llm, "ask_json", side_effect=steps):
            result = ask.answer_one("Who knows Docker?", self.corpus)
        self.assertEqual((result["error"], len(result["citations"])), (None, 1))

    def test_citation_inside_another_one(self):
        whole = {"resume_id": "r1", "page": 1, "quote": "Acme\n2020 - 2022"}
        self.assertTrue(ask._inside(whole | {"quote": "Acme"}, whole))
        self.assertFalse(ask._inside(whole | {"quote": "Acme", "page": 2}, whole))

    def test_a_claim_that_no_quote_can_show_is_no_objection(self):
        look = conditions(("job", ["Data Analyst"], False), ("skill", ["SQL"], True))
        result, _ = self.run_steps("Which analysts do not list SQL?", look, final(people=["r2"], citations=[("E1", "Initech")]),
                                   verdict(("was an analyst", [1]), ("does not list SQL", [], "missing from a resume")))
        self.assertEqual((result["answerable"], len(result["citations"])), (True, 1))

    def test_one_part_of_a_resume_is_one_citation_per_page(self):
        agent = ask.Agent("q", self.corpus)
        self.corpus.part_of = {("r1", 3): 0, ("r1", 5): 0, ("r1", 9): 1}
        source = {"page": 1, "quote": "Acme\nRiga\nAnalyst 2020 - 2022", "lines": [3, 4, 5]}
        agent.evidence = {
            "E1": {"key": ("chunk", 0), "resume_id": "r1", "text": "", "sources": [source]},
            "E2": {"key": ("item", "r1", 0), "resume_id": "r1", "text": "", "sources": [source | {"quote": "Acme", "lines": [3]}]},
            "E3": {"key": ("item", "r1", 1), "resume_id": "r1", "text": "", "sources": [{"page": 2, "quote": "SQL", "lines": [9]}]},
        }

        def quotes(*cited):
            action = final(people=["r1"], citations=cited)["action"]
            agent.steps = [{"action": action}]
            with mock.patch.object(llm, "ask_json", return_value=verdict()):
                return [(c["page"], c["quote"]) for c in agent._check(action, True)[0]["citations"]]

        whole = (1, "Acme\n…\nAnalyst 2020 - 2022")
        self.assertEqual(quotes(("E1", "Analyst, Acme (2020 – 2022)")), [whole])
        self.assertEqual(quotes(("E1", "Analyst 2020 - 2022"), ("E2", "Acme"), ("E1", "Pilot at Initech")), [whole])
        self.assertEqual(quotes(("E3", "SQL"), ("E2", "Acme")), [(2, "SQL"), (1, "Acme")])

    def test_invented_citation_becomes_a_refusal(self):
        wrong = final(people=["r1"], citations=[("E2", "Led 9 people."), ("E77", "Led 7 people.")])
        result, texts = self.run_steps("How many people did Jane Roe lead?", step("get_profile", people=["Jane Roe"]), wrong, wrong)
        self.assertIn("No citation could be confirmed", texts[-1])
        self.assertEqual((result["answerable"], result["citations"], result["answer"]), (False, [], ask.NOT_SUPPORTED))

    def test_looks_again_before_it_gives_up(self):
        no = final("Not found.", answerable=False)
        result, _ = self.run_steps("Who knows Rust?", conditions(("skill", ["Rust"], False)), no,
                                   step("search", query="Rust", people=None), no)
        self.assertFalse(result["answerable"])
        self.run_steps("Where did Jane Brown study?", no)  # the name alone settles it

    def test_last_step_has_to_be_the_answer(self):
        searches = [step("search", query=str(n), people=None) for n in range(ask.ROUNDS - 1)]
        with mock.patch.object(llm, "ask_json", side_effect=[*searches, final("No.", False)]) as called:
            ask.answer_one("q", self.corpus)
        schemas = [call.args[1] for call in called.call_args_list]
        self.assertEqual([s is ask.LAST_STEP for s in schemas], [False] * (ask.ROUNDS - 1) + [True])

    def test_repeated_action_ends_the_search(self):
        same = step("search", query="x", people=None)
        with mock.patch.object(llm, "ask_json", side_effect=[same, same, final("No.", False)]) as called:
            ask.answer_one("q", self.corpus)
        self.assertIs(called.call_args.args[1], ask.LAST_STEP)

    def test_scan(self):
        with mock.patch.object(llm, "ask_json", return_value={"matches": [{"resume_id": "r2", "lines": [1, 7]}]}) as called:
            text = ask.Agent("q", self.corpus)._scan("is a data analyst")
        self.assertIn("1 candidates were picked", text)  # line 1 belongs to r1 and is left out
        self.assertNotIn("r1", text)
        self.assertIn("total experience", called.call_args.args[0][1]["content"])


class CommandTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        for target, name, value in [
            (ask, "TRACE", self.dir / "trace.jsonl"), (ask, "load", lambda: ([], None, [])),
            (ask, "search", lambda *args: []),
        ]:
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_command(self, text, **llm_options):
        (self.dir / "q.jsonl").write_text(text, encoding="utf-8")
        with mock.patch.object(llm, "ask_json", **llm_options), contextlib.redirect_stdout(io.StringIO()):
            with contextlib.redirect_stderr(io.StringIO()):
                code = ask.run(self.dir / "q.jsonl", self.dir / "out" / "a.jsonl")
        lines = (self.dir / "out" / "a.jsonl").read_text(encoding="utf-8").splitlines()
        return code, [json.loads(line) for line in lines]

    def test_every_line_gets_an_answer(self):
        text = '\ufeff{"id": "a", "question": "x?"}\n\n{"query": "y?"}\nnot json\n{"id": 7}\n'
        code, answers = self.run_command(text, side_effect=[llm.LLMError("timeout"), final("No.", False), step(
            "search", query="y", people=None), final("No.", False)])
        self.assertEqual([a["id"] for a in answers], ["a", 3, 4, 7])
        self.assertEqual([a["answer"][:7] for a in answers], ["[ERROR]", "No.", "[ERROR]", "[ERROR]"])
        self.assertEqual(set(answers[0]), {"id", "answer", "citations", "answerable"})
        self.assertEqual(code, 0)

    def test_wrong_key_still_writes_every_line(self):
        code, answers = self.run_command('{"id": 1, "question": "x"}\n{"id": 2, "question": "y"}',
                                         side_effect=llm.LLMSetupError("wrong key"))
        self.assertEqual((code, len(answers)), (1, 2))
        self.assertTrue(all(a["answer"].startswith("[ERROR]") and not a["answerable"] for a in answers))


if __name__ == "__main__":
    unittest.main()
