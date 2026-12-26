"""tools/receipts.py, with small numbers: killed writers, writers at once and changed files."""
import contextlib, io, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import receipts


class Receipts(unittest.TestCase):
    def test_every_result_is_the_expected_one(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = receipts.main(["--kills", "5", "--writers", "4", "--rows", "10"])
        self.assertEqual(code, 0, out.getvalue())


if __name__ == "__main__":
    unittest.main()
