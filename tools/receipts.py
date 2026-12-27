"""Measure what happens to a ledger when writers are killed, when writers compete and when the files are
changed by hand. Prints one table; exit 1 if any result is not the expected one.

    python tools/receipts.py [--kills 40] [--writers 8] [--rows 50]

A killed process is not a power loss: the operating system keeps what was written."""
import argparse, contextlib, io, json, os, random, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)
import ledgerchain as lc

WRITER = ("import sys; sys.path.insert(0, sys.argv[1]); import ledgerchain as lc\n"
          "import time\n"
          "n, worst, since = 0, 0.0, time.time()\n"
          "while n < int(sys.argv[3]):\n"
          "    try:\n"
          "        row = lc.append_row(sys.argv[2], {'i': n, 'pad': 'x' * 2000})\n"
          "    except lc.LedgerError as e:\n"
          "        if e.code != 'LOCK_TIMEOUT': raise\n"
          "        print('timeout', flush=True); continue\n"
          "    n += 1\n"
          "    print(row['seq'], flush=True)\n"
          "    worst, since = max(worst, time.time() - since), time.time()\n"
          "print(worst, file=sys.stderr)\n")


def writer(path, rows, stderr=None):
    return subprocess.Popen([sys.executable, "-B", "-c", WRITER, ROOT, path, str(rows)], stdout=subprocess.PIPE, stderr=stderr, text=True)


def kills(folder, rounds, rng):
    """Kill a writer at a random moment. Every row it reported must still be in the file,
    whether the ledger then verifies or is refused."""
    seen = {"verified": 0, "refused": 0, "acknowledged rows": 0, "acknowledged rows missing from the file": 0,
            "next append failed": 0}
    for n in range(rounds):
        path = os.path.join(folder, "kill%d.jsonl" % n)
        p = writer(path, 10 ** 9)
        acked = [int(p.stdout.readline())]
        for _ in range(rng.randrange(20)):
            acked.append(int(p.stdout.readline()))
        try:
            p.wait(timeout=rng.random() * 0.02)
        except subprocess.TimeoutExpired:
            p.kill()
        acked += [int(x) for x in p.communicate()[0].split()]
        for left in (path + ".lock", path + ".lock.takeover"):   # the owner is dead: what an operator would do
            if os.path.exists(left):
                os.remove(left)
        ok = lc.verify_chain(path)[0]
        seen["acknowledged rows"] += len(acked)
        with open(path, "rb") as f:                              # complete lines only, also after a refusal
            stored = {json.loads(line)["seq"] for line in f.read().split(b"\n")[:-1]}
        seen["acknowledged rows missing from the file"] += len(set(acked) - stored)
        if not ok:
            seen["refused"] += 1
            continue
        seen["verified"] += 1
        try:
            lc.append_row(path, {"after": "kill"})
            seen["next append failed"] += not lc.verify_chain(path)[0]
        except lc.LedgerError:
            seen["next append failed"] += 1
    bad = seen["acknowledged rows missing from the file"] + seen["next append failed"]
    return seen, bad == 0


def contention(folder, writers, rows):
    path = os.path.join(folder, "many.jsonl")
    procs = [writer(path, rows, subprocess.PIPE) for _ in range(writers)]
    codes, timeouts, worst = [], 0, 0.0
    for p in procs:
        out, err = p.communicate()
        timeouts += out.split().count("timeout")
        if p.returncode:
            sys.stderr.write(err)
        else:
            worst = max(worst, float(err.split()[-1]))
        codes.append(p.returncode)
    stored = lc.read_rows(path)
    seen = {"writers": writers, "writers that failed": sum(c != 0 for c in codes), "rows expected": writers * rows,
            "rows stored": len(stored), "verifies": lc.verify_chain(path)[0],
            "LOCK_TIMEOUT refusals, then retried": timeouts,
            "longest time for one append, seconds": round(worst, 2)}
    good = not seen["writers that failed"] and seen["verifies"] and [r["seq"] for r in stored] == list(range(1, writers * rows + 1))
    return seen, good


def tamper(folder):
    """(change, found by verify, expected). The changes marked as documented limits are not found."""
    path = os.path.join(folder, "t.jsonl")
    for i in range(5):
        lc.append_row(path, {"i": i})
    with open(path, "rb") as f:
        lines = f.read().split(b"\n")[:-1]
    with open(path + ".head", "rb") as f:
        head = f.read()
    kept = lc.read_rows(path)[-1]["row_sha"]

    def forged(extra):
        out, prev, seq = [], lc.read_rows(path)[-1]["row_sha"], 5
        for _ in range(extra):
            seq += 1
            row = {"i": seq, "seq": seq, "prev_sha": prev}
            row["row_sha"] = prev = lc.row_sha(prev, row)
            out.append(lc._line(row).encode())
        return out

    def rewritten():
        out, prev = [], lc.ZERO
        for n in range(1, 6):
            row = {"i": 100 + n, "seq": n, "prev_sha": prev}
            row["row_sha"] = prev = lc.row_sha(prev, row)
            out.append(lc._line(row).encode())
        return out, json.dumps({"seq": 5, "row_sha": prev}).encode()

    two = forged(2)
    both, both_head = rewritten()
    cases = [("one value edited", [lines[0], lines[1].replace(b'"i": 1', b'"i": 9')] + lines[2:], head, b"\n", True),
             ("middle row removed", lines[:2] + lines[3:], head, b"\n", True),
             ("two rows swapped", [lines[0], lines[2], lines[1]] + lines[3:], head, b"\n", True),
             ("last row removed", lines[:4], head, b"\n", True),
             ("last row half written", lines[:4] + [lines[4][:20]], head, b"", True),
             ("two forged rows with right hashes", lines + two, head, b"\n", True),
             ("one forged row with a right hash (documented limit)", lines + two[:1], head, b"\n", False),
             ("head file deleted", lines, None, b"\n", True),
             ("ledger and head rewritten together (documented limit)", both, both_head, b"\n", False)]
    results = []
    for name, new_lines, new_head, end, expected in cases:
        with open(path, "wb") as f:
            f.write(b"\n".join(new_lines) + end)
        if new_head is None:
            os.remove(path + ".head")
        else:
            with open(path + ".head", "wb") as f:
                f.write(new_head)
        found = not lc.verify_chain(path)[0]
        results.append((name, found, expected))
    with contextlib.redirect_stdout(io.StringIO()):                       # its BROKEN line is not part of the table
        found = lc.main(["verify", path, "--expect", "5:" + kept]) == 1   # the files are still the rewritten pair
    results.append(("the same, checked against a head kept elsewhere", found, True))
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--kills", type=int, default=40)
    ap.add_argument("--writers", type=int, default=8)
    ap.add_argument("--rows", type=int, default=50)
    ap.add_argument("--seed", type=int, default=1)
    ns = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as folder:
        k, k_ok = kills(folder, ns.kills, random.Random(ns.seed))
        c, c_ok = contention(folder, ns.writers, ns.rows)
        t = tamper(folder)
    print("Python %s on %s" % (sys.version.split()[0], sys.platform))
    print("\n%d writers killed at random moments" % ns.kills)
    for name, v in k.items():
        print("  %s: %s" % (name, v))
    print("\nwriters at once")
    for name, v in c.items():
        print("  %s: %s" % (name, v))
    print("\nchanges made to the files")
    for name, found, expected in t:
        print("  %s: %s%s" % (name, "found" if found else "not found", "" if found == expected else "  (UNEXPECTED)"))
    good = k_ok and c_ok and all(f == e for _, f, e in t)
    print("\n" + ("all results as expected" if good else "UNEXPECTED RESULT"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
