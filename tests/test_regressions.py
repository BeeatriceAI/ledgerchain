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


class Audit(unittest.TestCase):
    """2026-12-27 audit: a verify beside a writer, two crashes in a row, and three faults of the lock."""
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.p = os.path.join(t.name, "ledger.jsonl")

    def fill(self, n, path=None):
        for i in range(n):
            lc.append_row(path or self.p, {"n": i})


class VerifyBesideAWriter(Audit):
    def test_rows_added_while_verify_reads_are_not_reported_as_damage(self):
        for name in ("read_rows", "read_anchor"):
            for when in ("after", "before"):
                for added in (3, 2, 1):
                    path = "%s-%s-%s-%d" % (self.p, name, when, added)
                    self.fill(3, path)
                    real, state = getattr(lc, name), {"done": False}

                    def meanwhile():
                        if not state["done"]:
                            state["done"] = True
                            self.fill(added, path)

                    def slow(p):
                        if when == "before":
                            meanwhile()
                        out = real(p)
                        if when == "after":
                            meanwhile()
                        return out

                    with self.subTest(name=name, when=when, added=added), mock.patch.object(lc, name, slow):
                        ok, _, why = lc.verify_chain(path)
                        self.assertTrue(state["done"])
                        self.assertTrue(ok, "a healthy ledger was called broken: " + why)

    def half_done(self, finish, delay=0.2):
        """Verify while a writer that holds the lock has done only half of its work."""
        with lc.FileLock(self.p + ".lock"):
            t = threading.Timer(delay, finish)
            t.start()
            got = lc.verify_chain(self.p)
            t.join()
        return got

    def test_a_row_that_is_just_being_written_is_not_a_torn_line(self):
        self.fill(3)
        with open(self.p, "rb") as f:
            whole = f.read()
        with open(self.p, "rb+") as f:
            f.truncate(len(whole) - 20)

        def finish():
            with open(self.p, "ab") as f:
                f.write(whole[-20:])

        self.assertEqual(self.half_done(finish), (True, 0, "ok (3 rows)"))

    def test_the_first_row_whose_head_is_just_being_written_is_not_a_missing_head(self):
        self.fill(1)
        anchor = lc.read_json(self.p + ".head")
        os.remove(self.p + ".head")
        self.assertEqual(self.half_done(lambda: lc.write_json_atomic(self.p + ".head", anchor)), (True, 0, "ok (1 rows)"))

    def test_a_head_that_is_just_being_replaced_is_not_a_missing_head(self):
        """Windows: the head cannot be opened while it is replaced. By the time the files look quiet again,
        the writer is done and its lock is gone."""
        self.fill(3)
        writer, real, state = lc.FileLock(self.p + ".lock"), lc.read_anchor, {"done": False}
        writer.__enter__()

        def replaced(p):
            if state["done"]:
                return real(p)
            state["done"] = True
            writer.__exit__(None, None, None)
            return None

        with mock.patch.object(lc, "read_anchor", replaced):
            self.assertEqual(lc.verify_chain(self.p), (True, 0, "ok (3 rows)"))

    def test_real_damage_is_still_reported_with_a_lock_file_there(self):
        self.fill(3)
        with open(self.p, "rb+") as f:
            f.truncate(os.path.getsize(self.p) - 20)
        for lock in (False, True):
            if lock:
                open(self.p + ".lock", "w").close()               # left behind, or a writer that waits
            start = time.monotonic()
            self.assertIn("torn write", lc.verify_chain(self.p)[2])
            self.assertLess(time.monotonic() - start, 10)

    def test_verify_beside_a_real_writer_never_says_broken(self):
        """The real thing, two processes. A long ledger, because the longer verify takes, the more often a row
        is added meanwhile; with 400 rows a slow machine did not show the fault."""
        prev, lines = lc.ZERO, []
        for seq in range(1, 4001):                                  # as append_row writes them, but at once
            row = {"event": "x", "seq": seq, "prev_sha": prev}
            row["row_sha"] = prev = lc.row_sha(prev, row)
            lines.append(lc._line(row) + "\n")
        with open(self.p, "w", encoding="utf-8", newline="\n") as f:
            f.write("".join(lines))
        lc.write_json_atomic(self.p + ".head", {"seq": 4000, "row_sha": prev})
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import ledgerchain as lc\nprint('go', flush=True)\n"
                "while True: lc.append_row(sys.argv[2], {'event': 'x'})")
        p = subprocess.Popen([sys.executable, "-B", "-c", code, ROOT, self.p], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(p.stdout.readline().strip(), "go")
            first, end, seen, looks = lc.head(self.p)[0], time.monotonic() + 12, [], 0
            while time.monotonic() < end and looks < 100:
                ok, _, why = lc.verify_chain(self.p)
                looks += 1
                if not ok:
                    seen.append(why)
            self.assertIsNone(p.poll(), "the writer stopped")
        finally:
            p.kill()
            p.communicate()
        self.assertEqual(seen[:1], [], "%d of %d looks" % (len(seen), looks))
        self.assertGreater(len(lc.read_rows(self.p)), first, "nothing was written meanwhile")


class Crash(BaseException):
    """Stops append_row where a killed process would stop."""


class CrashesInARow(Audit):
    def crash(self, at_first_write=False):
        rows, real = len(lc.read_rows(self.p)), lc.write_json_atomic

        def write(path, obj):
            if at_first_write or obj["seq"] > rows:
                raise Crash
            real(path, obj)

        with mock.patch.object(lc, "write_json_atomic", write), self.assertRaises(Crash):
            lc.append_row(self.p, {"n": "crash"})

    def test_two_crashes_before_the_head_do_not_lock_the_ledger(self):
        self.fill(2)
        for rows in (3, 4, 5):
            self.crash()
            self.assertEqual(lc.verify_chain(self.p), (True, 0, "ok (%d rows)" % rows))
        self.crash(at_first_write=True)                              # while it repairs the head
        self.assertEqual(lc.append_row(self.p, {"n": "next"})["seq"], 6)
        self.assertEqual(lc.verify_chain(self.p), (True, 0, "ok (6 rows)"))
        self.assertEqual(lc.read_anchor(self.p)[0], 6)

    def test_a_head_that_cannot_be_repaired_means_nothing_was_added(self):
        self.fill(2)
        self.crash()
        with mock.patch.object(lc.os, "replace", side_effect=PermissionError("held")), mock.patch.object(lc.time, "sleep"), \
                self.assertRaises(lc.LedgerError) as c:
            lc.append_row(self.p, {"n": "next"})
        self.assertEqual(c.exception.code, "WRITE_BLOCKED")
        with mock.patch.object(lc, "write_json_atomic", side_effect=OSError("disk full")), self.assertRaises(lc.LedgerError) as c:
            lc.append_row(self.p, {"n": "next"})
        self.assertEqual(c.exception.code, "WRITE_BLOCKED")
        self.assertEqual(len(lc.read_rows(self.p)), 3)

    def test_a_crash_on_the_very_first_row_stays_a_refusal(self):
        """One row without a head file looks the same as a head file that somebody deleted."""
        self.crash()
        self.assertEqual(lc.verify_chain(self.p), (False, 1, "saved head file is missing or unreadable"))
        with self.assertRaises(lc.LedgerError) as c:
            lc.append_row(self.p, {"n": "next"})
        self.assertEqual(c.exception.code, "CHAIN_BROKEN")


class LockFaults(Audit):
    def lose_the_lock(self, rows):
        """This writer stood still for so long that others took its lock over and added rows."""
        os.utime(self.p + ".lock", (1, 1))
        for i in range(rows):
            lc.append_row(self.p, {"by": "another writer", "i": i})

    def test_a_writer_that_lost_its_lock_adds_nothing(self):
        self.fill(1)
        real, state = lc._line, {"done": False}

        def slow(row):
            if row.get("by") == "slow writer" and not state["done"]:
                state["done"] = True
                self.lose_the_lock(1)
            return real(row)

        with mock.patch.object(lc, "_line", slow), self.assertRaises(lc.LedgerError) as c:
            lc.append_row(self.p, {"by": "slow writer"})
        self.assertEqual(c.exception.code, "LOCK_LOST")
        self.assertEqual(lc.verify_chain(self.p), (True, 0, "ok (2 rows)"))
        self.assertEqual(lc.append_row(self.p, {"by": "slow writer"})["seq"], 3)      # trying again stores it once

    def test_a_writer_that_lost_its_lock_after_the_row_does_not_turn_the_head_back(self):
        self.fill(1)
        real, state = os.fsync, {"done": False}

        def slow(fd):
            real(fd)
            if not state["done"]:
                state["done"] = True
                self.lose_the_lock(2)

        with mock.patch.object(lc.os, "fsync", slow), self.assertRaises(lc.LedgerError) as c:
            lc.append_row(self.p, {"by": "slow writer"})
        self.assertEqual(c.exception.code, "HEAD_NOT_WRITTEN")
        self.assertIn("seq 2", c.exception.detail)
        self.assertEqual([r.get("by") for r in lc.read_rows(self.p)], [None, "slow writer", "another writer", "another writer"])
        self.assertEqual(lc.verify_chain(self.p), (True, 0, "ok (4 rows)"))
        self.assertEqual(lc.read_anchor(self.p)[0], 4)

    def blocked(self, name, suffix, times=3):
        """Windows: another program has the file open, so this call fails for a moment."""
        real, left = getattr(os, name), [times]

        def call(path, *a, **kw):
            if str(path).endswith(suffix) and left[0]:
                left[0] -= 1
                raise PermissionError("another program has it open")
            return real(path, *a, **kw)
        return mock.patch.object(lc.os, name, call)

    def test_a_lock_file_that_is_blocked_for_a_moment_is_still_removed(self):
        with self.blocked("remove", ".lock"):
            self.fill(1)
        self.assertFalse(os.path.exists(self.p + ".lock"), "the lock file was left behind")

    def test_a_takeover_file_that_is_blocked_for_a_moment_is_still_removed(self):
        with open(self.p + ".lock", "w") as f:
            f.write("dead")
        os.utime(self.p + ".lock", (1, 1))
        with self.blocked("remove", ".takeover"):
            self.fill(1)
        self.assertFalse(os.path.exists(self.p + ".lock.takeover"), "the takeover file was left behind")

    @unittest.skipUnless(os.name == "nt", "elsewhere an open file can be removed")
    def test_a_reader_of_the_lock_file_does_not_make_it_stay(self):
        with lc.FileLock(self.p + ".lock"):
            f = open(self.p + ".lock")
            threading.Timer(0.1, f.close).start()
        self.assertFalse(os.path.exists(self.p + ".lock"))

    def test_a_lock_file_that_cannot_be_read_for_a_moment_is_not_a_lost_lock(self):
        real, left = open, [3]

        def opener(path, mode="r", *a, **kw):
            if str(path).endswith(".lock") and mode == "r" and left[0]:
                left[0] -= 1
                raise PermissionError("another program has it open")
            return real(path, mode, *a, **kw)

        with mock.patch.object(lc, "open", opener, create=True):
            self.assertEqual(lc.append_row(self.p, {"n": 1})["seq"], 1)
        self.assertEqual(left, [0])
        self.assertFalse(os.path.exists(self.p + ".lock"))

    def test_the_time_limit_holds_when_the_clock_is_set_back(self):
        lock, real, start, got = self.p + ".lock", time.time, time.time(), []
        open(lock, "w").close()

        def wait():
            try:
                with lc.FileLock(lock, wait_s=0.3):
                    got.append("entered")
            except lc.LedgerError as e:
                got.append(e.code)

        clock = iter([start])                                       # right once, then one hour behind
        t = threading.Thread(target=wait, daemon=True)
        try:
            with mock.patch.object(lc.time, "time", lambda: next(clock, real() - 3600)):
                t.start()
                t.join(5)
                self.assertEqual(got, ["LOCK_TIMEOUT"], "still waiting long after the limit")
        finally:
            # A writer that still waits must end before the folder goes. Else it dies of the missing folder, and
            # its error text can land in the middle of this test's report, which revert_check then cannot read.
            with contextlib.suppress(OSError):
                os.remove(lock)
            t.join(5)
            self.assertFalse(t.is_alive(), "the waiting writer did not end")


class DeepRows(Audit):
    """A row nested so deep that a later reader could not get it back. Seen on Python 3.11: 990 levels were
    stored, and verify then called the ledger unreadable for good."""
    @staticmethod
    def nested(levels, inner=dict):
        x = 0
        for _ in range(levels):
            x = {"a": x} if inner is dict else [x]
        return x

    def test_a_row_nested_deeper_than_100_levels_is_refused_and_nothing_is_written(self):
        for row in (self.nested(101), {"a": self.nested(100, list)}, self.nested(500), self.nested(990)):
            with self.assertRaises(lc.LedgerError) as c:
                lc.append_row(self.p, row)
            self.assertEqual(c.exception.code, "BAD_ROW")
        self.assertFalse(os.path.exists(self.p))

    def test_a_row_that_is_stored_can_be_read_back_from_a_deep_call_stack(self):
        lc.append_row(self.p, self.nested(100))
        lc.append_row(self.p, {"a": self.nested(99, list)})

        def deeper(n):
            return lc.verify_chain(self.p) if n == 0 else deeper(n - 1)

        self.assertEqual(deeper(300), (True, 0, "ok (2 rows)"))
        lc.append_row(self.p, {"event": "next"})

    def test_no_depth_is_stored_that_a_later_verify_cannot_read(self):
        # the fault itself, where the Python at hand has it (3.11: from 938 levels on)
        def deeper(n, path):
            return lc.verify_chain(path) if n == 0 else deeper(n - 1, path)

        for levels in range(900, 1000, 2):
            path = "%s.%d" % (self.p, levels)
            try:
                lc.append_row(path, self.nested(levels))
            except lc.LedgerError as e:
                self.assertEqual(e.code, "BAD_ROW")
                continue
            self.assertEqual(deeper(50, path), (True, 0, "ok (1 rows)"), "%d levels were stored" % levels)


class KeyClash(Audit):
    """Two keys of a Python dict that are the same key in JSON (1 and "1"): one of the two values was lost."""
    def test_two_keys_that_become_one_in_json_are_refused(self):
        for row in ({1: "a", "1": "b"}, {None: "a", "null": "b"}, {"x": [{True: "a", "true": "b"}]}):
            with self.assertRaises(lc.LedgerError) as c:
                lc.append_row(self.p, row)
            self.assertEqual(c.exception.code, "BAD_ROW")
            self.assertIn("repeated key", c.exception.detail)
        self.assertFalse(os.path.exists(self.p))


if __name__ == "__main__":
    unittest.main()
