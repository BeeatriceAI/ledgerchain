"""Every row of WHEN-SOMETHING-WENT-WRONG.md: make the state it describes, run verify and append on the command
line, and compare what they print with the table."""
import contextlib, functools, io, os, re, sys, tempfile, time, unittest
from unittest import mock
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)
import ledgerchain as lc


def cli(*args):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        lc.main(list(args))
    return out.getvalue().strip()


def table():
    """{id: (what verify says, what append says)}"""
    with open(os.path.join(ROOT, "WHEN-SOMETHING-WENT-WRONG.md"), encoding="utf-8") as f:
        rows = [x.strip().strip("|").split(" | ") for x in f if x.startswith("| ") and not x.startswith("| Id")]
    return {r[0].strip(): (r[2].strip("`"), r[3].strip("`")) for r in rows}


def fits(want, got):
    return re.fullmatch(".*".join(re.escape(x) for x in want.split("...")), got, re.S) is not None


class State:
    """One method for each row of the table. The ledger has two rows when it starts."""
    def __init__(self, path):
        self.p, self.append_first = path, False
        for i in range(2):
            lc.append_row(path, {"event": "e%d" % i})

    def lines(self):
        with open(self.p, encoding="utf-8") as f:
            return f.read().splitlines(True)

    def put(self, text, path=None):
        with open(path or self.p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def row_without_head(self):
        rows = lc.read_rows(self.p)
        row = {"event": "late", "seq": len(rows) + 1, "prev_sha": rows[-1]["row_sha"]}
        row["row_sha"] = lc.row_sha(row["prev_sha"], row)
        self.put("".join(self.lines()) + lc._line(row) + "\n")

    def left(self, suffix, age):
        self.put("dead", self.p + suffix)
        os.utime(self.p + suffix, (time.time() - age,) * 2)

    def crash_before_the_head(self):
        with mock.patch.object(lc, "write_json_atomic", side_effect=KeyboardInterrupt), contextlib.suppress(KeyboardInterrupt):
            lc.append_row(self.p, {"event": "late"})

    def one_row_by_hand(self):
        self.row_without_head()

    def crash_on_the_first_row(self):
        self.put(self.lines()[0])
        os.remove(self.p + ".head")

    def torn_last_line(self):
        self.put("".join(self.lines())[:-30])

    def head_missing(self):
        os.remove(self.p + ".head")

    def tail_dropped(self):
        self.put(self.lines()[0])

    def rows_beyond_the_head(self):
        self.row_without_head()
        self.row_without_head()

    def row_edited(self):
        self.put("".join(self.lines()).replace("e1", "changed"))

    def row_edited_and_hashed_again(self):
        first, second = lc.read_rows(self.p)
        first["event"] = "changed"
        first["row_sha"] = lc.row_sha(first["prev_sha"], first)
        self.put(lc._line(first) + "\n" + lc._line(second) + "\n")

    def line_rewritten(self):
        first, second = self.lines()
        self.put(first + second.replace(": ", ":", 1))

    def young_lock(self):
        self.left(".lock", 1)

    def old_lock(self):
        self.left(".lock", 130)

    def takeover_left(self):
        self.left(".lock", 130)
        self.left(".lock.takeover", 130)

    def lost_lock(self):
        real, state = lc._line, {"done": False}

        def slow(row):
            if row.get("event") == "next" and not state["done"]:
                state["done"] = True
                os.utime(self.p + ".lock", (1, 1))
                lc.append_row(self.p, {"event": "another writer"})
            return real(row)
        self.append_first = mock.patch.object(lc, "_line", slow)

    def no_ledger(self):
        os.remove(self.p)
        os.remove(self.p + ".head")

    def temporary_head_left(self):
        self.put("{", self.p + ".head.tmp-1-ab")


class Recovery(unittest.TestCase):
    def said(self, name):
        """(verify, append, verify after that) in the state of this row"""
        with tempfile.TemporaryDirectory() as d:
            state = State(os.path.join(d, "ledger.jsonl"))
            getattr(state, name.replace("-", "_"))()
            append = functools.partial(cli, "append", state.p, '{"event": "next"}')
            with mock.patch.object(lc, "FileLock", functools.partial(lc.FileLock, wait_s=0.2)):      # not 10 s for each row
                if state.append_first:
                    with state.append_first:
                        added = append()
                    first = cli("verify", state.p)
                else:
                    first, added = cli("verify", state.p), append()
            return [x.replace(state.p, "<name>") for x in (first, added, cli("verify", state.p))]

    def test_every_row_says_what_the_tools_say(self):
        rows = table()
        self.assertGreater(len(rows), 10)
        for name, (verify, append) in rows.items():
            with self.subTest(name):
                first, added, after = self.said(name)
                self.assertTrue(fits(verify, first), "verify: %r\ntable:  %r" % (first, verify))
                self.assertTrue(fits(append, added), "append: %r\ntable:  %r" % (added, append))
                if added.startswith("appended") or first.startswith("OK"):
                    self.assertTrue(after.startswith("OK"), after)
                else:                                                     # what was broken stays as it was
                    self.assertEqual(after, first)

    def test_every_state_has_a_row(self):
        made = {k.replace("_", "-") for k in vars(State) if not k.startswith("_")} - {"lines", "put", "row-without-head", "left"}
        self.assertEqual(made, set(table()))

    def test_another_message_does_not_fit(self):
        self.assertTrue(fits("appended seq 4 ...", "appended seq 4 row_sha ab"))
        self.assertFalse(fits("OK ok (3 rows)", "OK ok (30 rows)"))
        self.assertFalse(fits("appended seq 4 ...", "appended seq 3 row_sha ab"))

    def test_the_times_in_the_table_are_those_of_the_lock(self):
        lock = lc.FileLock("x")
        self.assertEqual((lock.wait_s, lock.stale_s), (10.0, 120.0))


if __name__ == "__main__":
    unittest.main()
