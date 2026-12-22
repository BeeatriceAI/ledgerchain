import json, os, sys, tempfile, threading, time, unittest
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
        return open(self.p, encoding="utf-8").read().splitlines()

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
        open(self.p, "w", encoding="utf-8").write("\n".join(L) + "\n")
        ok, bad, why = lc.verify_chain(self.p)
        self.assertFalse(ok); self.assertEqual(bad, 2)

    def test_dropped_middle_row(self):
        self.fill(); L = self.lines(); del L[1]
        open(self.p, "w", encoding="utf-8").write("\n".join(L) + "\n")
        self.assertFalse(lc.verify_chain(self.p)[0])

    def test_dropped_tail_caught_by_head(self):
        self.fill(); L = self.lines()[:2]
        open(self.p, "w", encoding="utf-8").write("\n".join(L) + "\n")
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

    def test_append_refuses_broken_chain(self):
        self.fill(); L = self.lines()[:2]
        open(self.p, "w", encoding="utf-8").write("\n".join(L) + "\n")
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
        open(lock, "w").write("dead 0")
        old = time.time() - 1000
        os.utime(lock, (old, old))
        lc.append_row(self.p, {"a": 1})
        self.assertTrue(lc.verify_chain(self.p)[0])

    def test_live_lock_times_out(self):
        lock = self.p + ".lock"
        open(lock, "w").write("alive")
        with self.assertRaises(lc.LedgerError) as c:
            with lc.FileLock(lock, wait_s=0.2):
                pass
        self.assertEqual(c.exception.code, "LOCK_TIMEOUT")

    def test_atomic_write(self):
        f = os.path.join(self.d, "x.json")
        lc.write_json_atomic(f, {"a": 1})
        self.assertEqual(lc.read_json(f), {"a": 1})

    def test_cli(self):
        self.assertEqual(lc.main(["append", self.p, '{"k": 1}']), 0)
        self.assertEqual(lc.main(["verify", self.p]), 0)
        self.assertEqual(lc.main(["append", self.p, "[1]"]), 1)


if __name__ == "__main__":
    unittest.main()
