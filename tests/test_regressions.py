"""Regression tests for the 2026-12-22 reviews. Two describe behaviour that was already right on
0.1.0: the separate processes and the hash format."""
import contextlib, io, json, os, subprocess, sys, tempfile, threading, time, unittest
from unittest import mock
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)
import ledgerchain as lc


def quiet(argv):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        rc = lc.main(argv)
    return rc, out.getvalue()


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.p = os.path.join(t.name, "ledger.jsonl")

    def test_nested_integer_keys_do_not_break_the_chain(self):
        # ints sort 9, 10 but their JSON strings sort "10", "9": the hash must be over what is stored
        lc.append_row(self.p, {"counts": {9: "a", 10: "b"}})
        self.assertEqual(lc.verify_chain(self.p), (True, 0, "ok (1 rows)"))
        lc.append_row(self.p, {"event": "next"})

    def test_reserved_keys_are_refused_not_overwritten(self):
        for k in ("seq", "prev_sha", "row_sha"):
            with self.assertRaises(lc.LedgerError) as c:
                lc.append_row(self.p, {k: 7})
            self.assertEqual(c.exception.code, "RESERVED_KEY")
        self.assertFalse(os.path.exists(self.p))

    def test_values_json_cannot_hold_are_refused_and_nothing_is_written(self):
        for bad in ({"x": float("nan")}, {"x": object()}, {"x": "\ud800"}, ["not", "a", "dict"]):
            with self.assertRaises(lc.LedgerError) as c:
                lc.append_row(self.p, bad)
            self.assertEqual(c.exception.code, "BAD_ROW")
        self.assertFalse(os.path.exists(self.p))

    def test_cli_verify_of_a_missing_ledger_is_not_ok(self):
        rc, out = quiet(["verify", self.p])
        self.assertEqual(rc, 1)
        self.assertIn("no such ledger", out)

    def test_second_contender_cannot_steal_a_lock_that_was_just_taken_over(self):
        lock = self.p + ".lock"
        with open(lock, "w") as f:
            f.write("dead 0")
        os.utime(lock, (1, 1))
        real, first, state = os.path.getmtime, lc.FileLock(lock, wait_s=0.3), {"done": False}

        def slow_look(path):
            """The second contender sees the stale time; before it acts, the first one takes over."""
            seen = real(path)
            if path == lock and not state["done"]:
                state["done"] = True
                first.__enter__()
            return seen

        with mock.patch.object(lc.os.path, "getmtime", slow_look):
            with self.assertRaises(lc.LedgerError) as c:
                lc.FileLock(lock, wait_s=0.3).__enter__()
        self.assertEqual(c.exception.code, "LOCK_TIMEOUT")
        self.assertTrue(first.still_mine())
        first.__exit__(None, None, None)

    def test_separate_processes_append_without_loss(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import ledgerchain as lc\n"
                "for i in range(10): lc.append_row(sys.argv[2], {'worker': sys.argv[3], 'i': i})")
        ps = [subprocess.Popen([sys.executable, "-c", code, ROOT, self.p, str(n)]) for n in range(4)]
        self.assertEqual([p.wait(60) for p in ps], [0] * 4)
        self.assertEqual(lc.verify_chain(self.p), (True, 0, "ok (40 rows)"))
        self.assertEqual(len({(r["worker"], r["i"]) for r in lc.read_rows(self.p)}), 40)

    def test_missing_last_newline_is_caught_before_the_next_append(self):
        lc.append_row(self.p, {"a": 1})
        with open(self.p, "rb+") as f:
            f.truncate(os.path.getsize(self.p) - 1)
        self.assertFalse(lc.verify_chain(self.p)[0])
        with self.assertRaises(lc.LedgerError):
            lc.append_row(self.p, {"a": 2})

    def test_hash_format_is_stable(self):
        # the published README receipt: a change here would make every existing ledger fail
        r = lc.append_row(self.p, {"event": "upload finished", "job": "demo-1", "bytes": 1024})
        self.assertEqual(r["row_sha"], "73a51ad9164a8e0621ed1a16a0497987a5a51c2c26309dd033e485c76289edbb")

    def test_line_edited_into_a_different_text_with_the_same_values_is_caught(self):
        lc.append_row(self.p, {"by": "operator", "n": {"a": 1}, "event": "approval"})
        with open(self.p, encoding="utf-8") as f:
            good = f.read()
        for old, new in (('"by": "operator"', '"by": "INTRUDER", "by": "operator"'), ('{"a": 1}', '{"a": 2, "a": 1}'),
                         ('"by": "operator"', '"by":\t"operator"'), ("operator", "op\\u0065rator")):
            self.assertIn(old, good)
            with open(self.p, "w", encoding="utf-8", newline="\n") as f:
                f.write(good.replace(old, new))
            self.assertFalse(lc.verify_chain(self.p)[0], new)
            self.assertIn("line 1", lc.verify_chain(self.p)[2])

    def test_cli_append_refuses_a_repeated_key(self):
        rc, out = quiet(["append", self.p, '{"by": "a", "by": "b"}'])
        self.assertEqual(rc, 1)
        self.assertIn("repeated key", out)

    def test_every_single_byte_change_is_caught(self):
        for i in range(3):
            lc.append_row(self.p, {"event": "e%d" % i})
        with open(self.p, "rb") as f:
            good = f.read()
        missed = []
        for i in range(len(good)):
            bad = bytearray(good)
            bad[i] ^= 1
            with open(self.p, "wb") as f:
                f.write(bad)
            if lc.verify_chain(self.p)[0]:
                missed.append((i, good[i:i + 1]))
        self.assertEqual(missed, [])


class LeftoverTakeover(unittest.TestCase):
    """A process that dies during a takeover leaves `<lock>.takeover`; every later append times out."""
    def timeout(self, age):
        with tempfile.TemporaryDirectory() as d:
            lock = os.path.join(d, "l.lock")
            for path in (lock, lock + ".takeover"):
                with open(path, "w") as f:
                    f.write("dead")
                os.utime(path, (time.time() - age,) * 2)
            with self.assertRaises(lc.LedgerError) as c:
                with lc.FileLock(lock, wait_s=0.2, stale_s=60):
                    pass
            self.assertEqual(c.exception.code, "LOCK_TIMEOUT")
            self.assertTrue(os.path.exists(lock + ".takeover"), "the file is named, never removed")
            return c.exception.detail

    def test_the_timeout_names_the_takeover_file_that_was_left_behind(self):
        self.assertIn("l.lock.takeover was left behind", self.timeout(age=600))

    def test_a_fresh_takeover_file_is_not_called_left_behind(self):
        self.assertNotIn("left behind", self.timeout(age=1))


class Cycle2(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.p = os.path.join(t.name, "ledger.jsonl")

    def test_verify_chain_of_a_missing_ledger_is_not_ok(self):
        ok, bad, why = lc.verify_chain(self.p)
        self.assertEqual((ok, bad), (False, 0))
        self.assertIn("no such ledger", why)
        lc.append_row(self.p, {"n": 1})                 # the first row still works
        self.assertTrue(lc.verify_chain(self.p)[0])

    def test_threads_writing_one_json_file_do_not_fail(self):
        errors = []

        def write():
            for i in range(150):
                try:
                    lc.write_json_atomic(self.p, {"i": i})
                except Exception as e:
                    errors.append(type(e).__name__)

        threads = [threading.Thread(target=write) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(lc.read_json(self.p), {"i": 149})
        self.assertEqual(os.listdir(os.path.dirname(self.p)), ["ledger.jsonl"])

    def test_two_writes_in_the_same_millisecond_use_different_temp_files(self):
        """The same defect as above without depending on thread timing: a second write of the same path
        runs completely while the first one is about to replace the file."""
        real, state = os.replace, {"nested": False}

        def replace(src, dst):
            if not state["nested"]:
                state["nested"] = True
                lc.write_json_atomic(self.p, {"i": 2})
            return real(src, dst)

        with mock.patch.object(lc.time, "time", return_value=1000.0), mock.patch.object(lc.os, "replace", replace):
            lc.write_json_atomic(self.p, {"i": 1})
        self.assertEqual(lc.read_json(self.p), {"i": 1})

    def test_cli_head_prints_the_anchor_and_expect_checks_it(self):
        lc.append_row(self.p, {"n": 1})
        second = lc.append_row(self.p, {"n": 2})
        rc, out = quiet(["head", self.p])
        self.assertEqual((rc, out.strip()), (0, "2:%s" % second["row_sha"]))
        anchor = out.strip()
        lc.append_row(self.p, {"n": 3})                 # later rows are fine
        self.assertEqual(quiet(["verify", self.p, "--expect", anchor])[0], 0)
        os.remove(self.p)                               # both files rewritten consistently
        os.remove(self.p + ".head")
        for n in (1, 9, 3):
            lc.append_row(self.p, {"n": n})
        self.assertEqual(quiet(["verify", self.p])[0], 0)
        rc, out = quiet(["verify", self.p, "--expect", anchor])
        self.assertEqual(rc, 1)
        self.assertIn("BROKEN row 2", out)
        self.assertEqual(quiet(["verify", self.p, "--expect", "9:" + "0" * 64])[0], 1)

    def test_cli_head_of_a_missing_or_broken_ledger_fails(self):
        self.assertEqual(quiet(["head", self.p])[0], 1)
        with open(self.p, "w") as f:
            f.write("torn")
        self.assertEqual(quiet(["head", self.p])[0], 1)


class FollowUp(unittest.TestCase):
    """2026-12-22 review: WRITE_BLOCKED after the row was written made a retry store it twice."""
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.p = os.path.join(t.name, "ledger.jsonl")

    def blocked(self):
        """The head file cannot be replaced, as when a Windows reader holds it."""
        return mock.patch.object(lc.os, "replace", side_effect=PermissionError("held"))

    def test_write_blocked_means_nothing_was_written(self):
        for already in (0, 2):
            for i in range(len(lc.read_rows(self.p)), already):
                lc.append_row(self.p, {"n": i})
            with self.blocked(), mock.patch.object(lc.time, "sleep"), self.assertRaises(lc.LedgerError) as c:
                lc.append_row(self.p, {"n": "new"})
            self.assertEqual(c.exception.code, "WRITE_BLOCKED")
            self.assertEqual([r["n"] for r in lc.read_rows(self.p)], list(range(already)))
            self.assertTrue(lc.verify_chain(self.p)[0], already)
        lc.append_row(self.p, {"n": "new"})                            # the retry stores it once
        self.assertEqual([r["n"] for r in lc.read_rows(self.p)], [0, 1, "new"])

    def test_if_the_row_cannot_be_taken_back_the_error_says_it_is_there(self):
        lc.append_row(self.p, {"n": 0})
        with self.blocked(), mock.patch.object(lc.time, "sleep"), \
                mock.patch.object(lc.os, "truncate", side_effect=PermissionError("held")), \
                self.assertRaises(lc.LedgerError) as c:
            lc.append_row(self.p, {"n": 1})
        self.assertEqual(c.exception.code, "HEAD_NOT_WRITTEN")
        self.assertIn("seq 2", c.exception.detail)
        self.assertEqual(len(lc.read_rows(self.p)), 2)

    def test_head_of_a_missing_or_deleted_ledger_is_not_the_empty_chain(self):
        self.assertEqual(lc.head(self.p), (0, "missing"))
        lc.append_row(self.p, {"n": 0})
        os.remove(self.p)                                              # the head file remains
        self.assertEqual(lc.head(self.p), (0, "missing"))
        open(self.p, "w").close()
        self.assertEqual(lc.head(self.p), (0, lc.ZERO))


class TakeBack(unittest.TestCase):
    """2026-12-22 review: when the row cannot be taken out safely, say so and keep every other row."""
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.p = os.path.join(t.name, "ledger.jsonl")
        lc.append_row(self.p, {"n": 0})

    def failed_append(self, before_failing=lambda: None, **patches):
        def fail(*a):
            before_failing()
            raise lc.LedgerError("WRITE_BLOCKED", "head held")
        with mock.patch.object(lc, "write_json_atomic", side_effect=fail), self.assertRaises(lc.LedgerError) as c:
            lc.append_row(self.p, {"n": 1, "pad": "x" * 200})
        return c.exception.code

    def content(self):
        with open(self.p, "rb") as f:
            return f.read()

    def test_a_truncate_that_does_nothing_is_not_reported_as_nothing_written(self):
        with mock.patch.object(lc.os, "truncate"):            # Windows does this to a memory-mapped file
            self.assertEqual(self.failed_append(), "HEAD_NOT_WRITTEN")

    def test_another_writers_shorter_row_is_never_cut(self):
        first = self.content()
        other = b'{"other": "committed"}\n'

        def replaced():
            with open(self.p, "wb") as f:
                f.write(first + other)

        self.assertEqual(self.failed_append(replaced), "HEAD_NOT_WRITTEN")
        self.assertEqual(self.content(), first + other)

    def test_a_writer_that_lost_its_lock_does_not_truncate(self):
        def stolen():
            with open(self.p + ".lock", "w") as f:
                f.write("another-writer 0")

        self.assertEqual(self.failed_append(stolen), "HEAD_NOT_WRITTEN")
        self.assertEqual(len(lc.read_rows(self.p)), 2)

    def test_unreleased_code_does_not_carry_a_released_version(self):
        with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
            newest = f.read().split("\n## ")[1].splitlines()[0]
        with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as f:
            self.assertIn('version = "%s"' % lc.__version__, f.read())
        self.assertIn(lc.__version__, newest)
        self.assertEqual("Unreleased" in newest, lc.__version__.endswith(".dev0"), newest)


if __name__ == "__main__":
    unittest.main()
