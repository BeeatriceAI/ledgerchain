import contextlib, io, json, os, sys, tempfile, threading, time, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ledgerchain as lc


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.p = os.path.join(self.d, "ledger.jsonl")

    def fill(self, n=3):
        for i in range(n):
            lc.append_row(self.p, {"event": "e%d" % i})

    def lines(self):
        with open(self.p, encoding="utf-8") as f:
            return f.read().splitlines()

    def put(self, text, path=None):
        with open(path or self.p, "w", encoding="utf-8") as f:
            f.write(text)

    def test_append_and_verify(self):
        self.fill()
        self.assertTrue(lc.verify_chain(self.p)[0])
        self.assertEqual(lc.head(self.p)[0], 3)

    def test_empty_ledger_verifies(self):
        open(self.p, "w").close()                     # it exists; a missing one does not verify
        self.assertTrue(lc.verify_chain(self.p)[0])

    def test_edited_row(self):
        self.fill()
        L = self.lines()
        r = json.loads(L[1]); r["event"] = "changed"; L[1] = json.dumps(r, sort_keys=True)
        self.put("\n".join(L) + "\n")
        ok, bad, why = lc.verify_chain(self.p)
        self.assertFalse(ok); self.assertEqual(bad, 2)

    def test_dropped_middle_row(self):
        self.fill(); L = self.lines(); del L[1]
        self.put("\n".join(L) + "\n")
        self.assertFalse(lc.verify_chain(self.p)[0])

    def test_dropped_tail_caught_by_head(self):
        self.fill(); L = self.lines()[:2]
        self.put("\n".join(L) + "\n")
        ok, bad, why = lc.verify_chain(self.p)
        self.assertFalse(ok); self.assertIn("tail dropped", why)

    def test_missing_head_file(self):
        self.fill(); os.remove(self.p + ".head")
        self.assertFalse(lc.verify_chain(self.p)[0])

    def test_torn_line(self):
        self.fill()
        with open(self.p, "a", encoding="utf-8") as f:
            f.write('{"seq": 4, "tru')
        self.assertFalse(lc.verify_chain(self.p)[0])

    def add_without_head(self, n):
        """Rows with the right hashes, written past append_row or before a crash: the head file stays."""
        for i in range(n):
            rows = lc.read_rows(self.p)
            r = {"event": "late", "seq": len(rows) + 1, "prev_sha": rows[-1]["row_sha"]}
            r["row_sha"] = lc.row_sha(r["prev_sha"], r)
            with open(self.p, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(r, sort_keys=True) + "\n")

    def test_rows_beyond_the_head(self):
        self.fill(2)
        self.add_without_head(2)
        ok, bad, why = lc.verify_chain(self.p)
        self.assertIn("rows beyond the saved head", why)
        self.assertEqual((ok, bad), (False, 3))

    def test_one_row_ahead_of_the_head_is_repaired_by_the_next_append(self):
        self.fill(2)
        self.add_without_head(1)
        self.assertEqual(lc.verify_chain(self.p), (True, 0, "ok (3 rows)"))
        lc.append_row(self.p, {"event": "next"})
        self.assertEqual(lc.read_anchor(self.p)[0], 4)
        self.assertEqual(lc.verify_chain(self.p), (True, 0, "ok (4 rows)"))

    def test_append_refuses_broken_chain(self):
        self.fill(); L = self.lines()[:2]
        self.put("\n".join(L) + "\n")
        with self.assertRaises(lc.LedgerError) as c:
            lc.append_row(self.p, {"event": "x"})
        self.assertEqual(c.exception.code, "CHAIN_BROKEN")

    def test_concurrent_appends(self):
        errs = []
        def w(i):
            try:
                lc.append_row(self.p, {"w": i})
            except Exception as e:  # pragma: no cover
                errs.append(e)
        th = [threading.Thread(target=w, args=(i,)) for i in range(8)]
        [t.start() for t in th]; [t.join() for t in th]
        self.assertEqual(errs, [])
        self.assertEqual(lc.head(self.p)[0], 8)
        self.assertTrue(lc.verify_chain(self.p)[0])

    def test_stale_lock_taken_over(self):
        lock = self.p + ".lock"
        self.put("dead 0", lock)
        old = time.time() - 1000
        os.utime(lock, (old, old))
        lc.append_row(self.p, {"a": 1})
        self.assertTrue(lc.verify_chain(self.p)[0])

    def test_waiting_writer_polls_at_short_uneven_intervals(self):
        sleeps = []
        with lc.FileLock(self.p + ".lock"), mock.patch.object(lc.time, "sleep", sleeps.append):
            with self.assertRaises(lc.LedgerError):
                with lc.FileLock(self.p + ".lock", wait_s=0.05):
                    pass
        self.assertTrue(sleeps and max(sleeps) <= 0.01)
        self.assertGreater(len(set(sleeps)), 1)

    def test_live_lock_times_out(self):
        lock = self.p + ".lock"
        self.put("alive", lock)
        with self.assertRaises(lc.LedgerError) as c:
            with lc.FileLock(lock, wait_s=0.2):
                pass
        self.assertEqual(c.exception.code, "LOCK_TIMEOUT")

    def test_atomic_write(self):
        f = os.path.join(self.d, "x.json")
        lc.write_json_atomic(f, {"a": 1})
        self.assertEqual(lc.read_json(f), {"a": 1})

    def test_a_write_that_stops_in_the_middle_leaves_the_old_file(self):
        f = os.path.join(self.d, "x.json")
        lc.write_json_atomic(f, {"a": 1})
        with mock.patch.object(lc.os, "fsync", side_effect=OSError("disk gone")), self.assertRaises(OSError):
            lc.write_json_atomic(f, {"a": 2})
        self.assertEqual(lc.read_json(f), {"a": 1})

    def test_cli(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):                  # what it prints is compared, not shown
            self.assertEqual(lc.main(["append", self.p, '{"k": 1}']), 0)
            self.assertEqual(lc.main(["verify", self.p]), 0)
            self.assertEqual(lc.main(["append", self.p, "[1]"]), 1)
        said = out.getvalue().splitlines()
        self.assertEqual([x.split()[0] for x in said], ["appended", "OK", "REFUSED"], said)
        self.assertEqual(said[1], "OK ok (1 rows)")


if __name__ == "__main__":
    unittest.main()
