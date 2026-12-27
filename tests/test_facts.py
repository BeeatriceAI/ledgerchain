"""The facts line of the README is the one tools/facts.py writes, and the receipts in the README are the kept
file, so neither can go stale. Also: no test count typed by hand, and the tool can say no."""
import contextlib, io, os, re, sys, unittest
from unittest import mock
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import facts


class Facts(unittest.TestCase):
    def setUp(self):
        self.readme = facts.text("README.md")

    def test_the_readme_carries_the_current_facts(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = facts.main(["--check"])
        self.assertEqual(code, 0, out.getvalue())

    def test_an_old_line_is_refused(self):
        old = self.readme.replace("%d tests" % facts.tests(), "%d tests" % (facts.tests() - 1))
        self.assertNotEqual(old, self.readme)
        real = facts.text
        with mock.patch.object(facts, "text", lambda *parts: old if parts == ("README.md",) else real(*parts)):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(facts.main(["--check"]), 1)
        self.assertIn("python tools/facts.py --write", out.getvalue())
        self.assertIsNone(facts.in_readme("no markers here"))

    def test_a_measured_coverage_that_is_not_the_stated_one_is_refused(self):
        stated = facts.stated_coverage(self.readme)
        for measured, code in ((stated, 0), (stated - 1, 0), (stated - 2, 1), (stated + 2, 1)):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(facts.main(["--check", "--coverage", str(measured)]), code, measured)
        self.assertIsNone(facts.stated_coverage("no markers here"))

    def test_every_fact_is_read_from_a_file(self):
        workflow = facts.text(".github", "workflows", "tests.yml")
        self.assertEqual(sum(len(v) for _, v in facts.platforms()), len(re.findall(r"^\s*- \{os: ", workflow, re.M)))
        self.assertIn("--fail-under=%d" % facts.coverage_floor(), workflow)
        here, released, last, day = facts.releases()
        self.assertIn("## %s - %s" % (last, day), facts.text("CHANGELOG.md"))
        self.assertIn('version = "%s"' % here, facts.text("pyproject.toml"))
        self.assertEqual(released, not here.endswith(".dev0"))
        self.assertGreater(facts.tests(), 0)

    def test_no_test_count_is_typed_by_hand(self):
        rest = self.readme.replace(facts.in_readme(self.readme), "")
        self.assertEqual(re.findall(r"\b\d+ tests\b", rest), [])

    def test_the_receipts_in_the_readme_are_the_kept_file(self):
        named = re.findall(r"`(receipts/[\w.-]+\.txt)`, whole and unchanged", self.readme)
        self.assertEqual(len(named), 1, named)
        kept = facts.text(*named[0].split("/")).strip("\n")
        self.assertIn("```\n%s\n```" % kept, self.readme)
        self.assertTrue(kept.endswith("all results as expected"))


if __name__ == "__main__":
    unittest.main()
