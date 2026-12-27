"""CORRECTIONS.md is the list in corrections.json, and the list fits the git history: what was said was really
there, from the first commit named until the last one, and it is not said today."""
import json, os, subprocess, unittest
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def text(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


def git(*args):
    p = subprocess.run(("git",) + args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return p.stdout.decode("utf-8", "replace").replace("\r\n", "\n") if p.returncode == 0 else None


class Corrections(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads(text("tests", "corrections.json"))
        self.assertTrue(self.rows)

    def test_the_page_is_the_list_that_is_checked(self):
        lines = [x for x in text("CORRECTIONS.md").splitlines() if x.startswith("| ") and not x.startswith("| Id")]
        self.assertEqual(lines, ["| %s | %s | `%s` | %s (`%s`) | %s (`%s`, %s) | %s |" % (
            r["id"], r["said"], r["file"], r["from"], r["first"], r["until"], r["ended"], r["how"], r["true"]) for r in self.rows])

    def test_what_was_removed_is_not_said_today(self):
        for r in self.rows:
            self.assertIn(r["how"], ("removed", "fixed"))
            if r["how"] == "removed":
                self.assertNotIn(r["text"], text(r["file"]), r["id"])

    def test_the_words_and_the_dates_are_those_of_the_git_history(self):
        if any(git("cat-file", "-e", r[k] + "^{commit}") is None for r in self.rows for k in ("first", "ended")):
            self.skipTest("the git history is not here (a downloaded archive, or a shallow clone)")
        for r in self.rows:
            def at(commit):
                return git("show", "%s:%s" % (commit, r["file"])) or ""
            self.assertIn(r["text"], at(r["first"]), r["id"])
            self.assertIn(r["text"], at(r["ended"] + "^"), r["id"])
            if r["how"] == "removed":
                self.assertNotIn(r["text"], at(r["ended"]), r["id"])
            for commit, day in ((r["first"], r["from"]), (r["ended"], r["until"])):
                self.assertEqual(git("show", "-s", "--format=%as", commit).strip(), day, r["id"])


if __name__ == "__main__":
    unittest.main()
