"""ledgerchain: an append-only JSONL ledger with a hash chain, a saved head, an
exclusive file lock and atomic JSON writes. Standard library only, no network.

Each row stores seq, prev_sha and row_sha, where
row_sha = sha256(prev_sha + ":" + canonical JSON of the row without prev_sha/row_sha).
A side file `<ledger>.head` stores the newest (seq, row_sha) so that a dropped
tail or a wholesale rewrite is caught as well as an edited, reordered or dropped
middle row.

What this is NOT: a signature scheme or a tamper-proof store. It does not say
who wrote a row: one row added at the end by hand, with a right hash, passes
verify and the next append builds on it. Someone who rewrites the ledger and
the head file consistently is not caught. It protects
against accidents, partial writes, concurrent writers and sloppy edits.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import time

__version__ = "0.3.0.dev0"
ZERO = "0" * 64


class LedgerError(Exception):
    """A coded refusal. `code` is a stable string; `detail` is human-readable."""

    def __init__(self, code, detail=""):
        self.code = code
        self.detail = detail
        super().__init__("%s: %s" % (code, detail))


def need(ok, code, detail=""):
    if not ok:
        raise LedgerError(code, detail)


# ------------------------------------------------------------------ files

def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json_atomic(path, obj):
    """Write to a temp file in the same folder, then replace. A reader never
    sees a half-written job file."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = "%s.tmp-%d-%s" % (path, os.getpid(), os.urandom(8).hex())     # one per call, not per millisecond
    with open(tmp, "x", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    last = None
    for _ in range(40):                      # Windows: a reader holding the file blocks replace
        try:
            os.replace(tmp, path)
            return
        except PermissionError as e:
            last = e
            time.sleep(0.05)
    try:
        os.remove(tmp)
    except OSError:
        pass
    raise LedgerError("WRITE_BLOCKED", "%s: %s" % (path, last))


def _patiently(step):
    """Do step(). On Windows another program (a virus scanner, a backup, a viewer) can block a file for a
    moment, so try for 2 s. None if the file is not there, or stays blocked."""
    end = time.monotonic() + 2.0
    while True:
        try:
            return step()
        except FileNotFoundError:
            return None
        except OSError:
            if time.monotonic() > end:
                return None
            time.sleep(0.01)


class FileLock:
    """Exclusive lock by O_CREAT|O_EXCL on a lock file that holds a unique
    token. A lock older than stale_s is treated as left by a dead process.
    Only the holder of `<path>.takeover` may remove a stale lock, and it looks
    at the age again first, so a contender that saw the old lock cannot remove
    the new one. Release removes the file only if it still holds this holder's
    token. Hold a lock for seconds, never minutes: a holder slower than stale_s
    can lose it, so ask still_mine() just before you write. The age is taken
    from the clock of the machine: if that jumps forward, a live lock looks old.
    If another program blocks the lock file for more than 2 s while it is
    released, it stays until it is stale. If a process dies inside a takeover, `<path>.takeover` stays
    behind and later takeovers time out (LOCK_TIMEOUT) until it is removed."""

    def __init__(self, path, wait_s=10.0, stale_s=120.0):
        self.path = path
        self.wait_s = wait_s
        self.stale_s = stale_s
        self.held = False
        self.token = "%d-%s" % (os.getpid(), hashlib.sha256(os.urandom(16)).hexdigest()[:16])

    def _has_my_token(self):
        with open(self.path, "r", encoding="ascii", errors="replace") as f:
            return f.read().startswith(self.token)

    def still_mine(self):
        return self.held and bool(_patiently(self._has_my_token))

    def _is_stale(self):
        try:
            return time.time() - os.path.getmtime(self.path) > self.stale_s
        except OSError:
            return False

    def _remove_stale(self):
        """True if this contender removed a stale lock file."""
        guard = self.path + ".takeover"
        try:
            os.close(os.open(guard, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        except OSError:                              # another contender is at it
            return False
        try:
            if not self._is_stale():                 # it was replaced since we looked
                return False
            os.remove(self.path)
            return True
        except OSError:
            return False
        finally:
            _patiently(lambda: os.remove(guard))     # left behind, it would block every later takeover

    def _leftover(self):
        """For LOCK_TIMEOUT: an old takeover file blocks every later takeover, so name it."""
        guard = self.path + ".takeover"
        try:
            old = time.time() - os.path.getmtime(guard) > self.stale_s
        except OSError:
            return ""
        return " (%s was left behind; check that no writer is running, then delete it)" % guard if old else ""

    def __enter__(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        deadline = time.monotonic() + self.wait_s          # not time.time(): the clock may be set back
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, ("%s %f" % (self.token, time.time())).encode("ascii"))
                os.close(fd)
                self.held = True
                return self
            except (FileExistsError, PermissionError):
                if self._is_stale() and self._remove_stale():
                    continue
                if time.monotonic() > deadline:
                    raise LedgerError("LOCK_TIMEOUT", self.path + self._leftover())
                time.sleep(random.uniform(0.001, 0.01))     # short and uneven: a fixed 0.05 s left waiters behind

    def __exit__(self, *exc):
        if self.held:
            _patiently(self._release)
            self.held = False
        return False

    def _release(self):
        if self._has_my_token():                     # looked at again before each try
            os.remove(self.path)


# ------------------------------------------------------------------ chain

def row_sha(prev_sha, row):
    canonical = {k: v for k, v in row.items() if k not in ("prev_sha", "row_sha")}
    blob = json.dumps(canonical, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(prev_sha.encode("ascii") + b":" + blob).hexdigest()


def _no_repeats(pairs):
    """json.loads keeps the last of two equal keys; a person or another tool may read the first."""
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("repeated key in a JSON object")
    return out


def _line(row):
    """The one text form in which a row is stored."""
    return json.dumps(row, ensure_ascii=False, sort_keys=True)


def read_rows(path):
    """Every non-empty line must be a JSON object in exactly the form append_row
    writes; anything else raises LedgerError(BAD_ROW) (a torn, foreign or
    rewritten line is never skipped silently). Empty lines and white space at
    the ends of a line are ignored."""
    rows = []
    if os.path.exists(path):
        try:
            with open(path, "rb") as f:
                text = f.read().decode("utf-8")
        except (OSError, UnicodeDecodeError) as e:       # held by another process, or not UTF-8
            raise LedgerError("UNREADABLE", "%s: %s" % (path, e))
        # append_row always ends a row with "\n"; without it the next row would join the last one
        need(not text or text.endswith("\n"), "BAD_ROW", "%s: no newline at the end (torn write?)" % path)
        for n, line in enumerate(text.split("\n"), start=1):
            line = line.strip(" \t\r")
            if not line:
                continue
            try:
                r = json.loads(line, object_pairs_hook=_no_repeats)
            except (ValueError, RecursionError) as e:
                raise LedgerError("BAD_ROW", "%s line %d: %s" % (path, n, e))
            need(isinstance(r, dict), "BAD_ROW", "%s line %d is not an object" % (path, n))
            need(line == _line(r), "BAD_ROW", "%s line %d is not in the form append_row writes (edited?)" % (path, n))
            rows.append(r)
    return rows


def _anchor_path(path):
    return path + ".head"


def read_anchor(path):
    try:
        a = read_json(_anchor_path(path))
        return int(a["seq"]), str(a["row_sha"])
    except Exception:
        return None


MAX_DEPTH = 100


def _depth(value):
    """How many objects and lists lie inside each other at the deepest place; a row without any is 1.
    A loop and no recursion, so that the answer does not depend on how deep the caller already is."""
    deepest, todo = 0, [(value, 1)]
    while todo:
        v, d = todo.pop()
        if isinstance(v, (dict, list)):
            deepest = max(deepest, d)
            todo.extend((x, d + 1) for x in (v.values() if isinstance(v, dict) else v))
    return deepest


def stored_form(row):
    """The row exactly as a reader will get it back from the file. Hashing this
    (and not the Python object) keeps the hash right for int keys and tuples.
    A row nested deeper than MAX_DEPTH is refused: how deep JSON can be read
    depends on the Python version and on the caller, so a deeper row could be
    stored here and be unreadable for a later verify."""
    need(isinstance(row, dict), "BAD_ROW", "row must be a JSON object")
    try:
        text = json.dumps(row, ensure_ascii=False, allow_nan=False)
        text.encode("utf-8")
        out = json.loads(text, object_pairs_hook=_no_repeats)     # 1 and "1" are one key in JSON
    except (TypeError, ValueError, RecursionError) as e:
        raise LedgerError("BAD_ROW", "row cannot be stored as JSON: %s" % e)
    need(_depth(out) <= MAX_DEPTH, "BAD_ROW", "row is nested more than %d levels deep" % MAX_DEPTH)
    for k in ("seq", "prev_sha", "row_sha"):
        need(k not in out, "RESERVED_KEY", "%r is set by the ledger; use another name" % k)
    return out


def _take_back(lock, path, size, data, seq, cause):
    """Remove what a failed append left, so the caller can safely try again. Only under the lock,
    and only if nothing but our own bytes (all or the start of them) was added."""
    try:
        now = os.path.getsize(path) if os.path.exists(path) else 0
        if now == size:
            return
        need(lock.still_mine(), "HEAD_NOT_WRITTEN", "the lock was lost")
        with open(path, "rb") as f:
            f.seek(size)
            tail = f.read()
        need(now > size and data.startswith(tail), "HEAD_NOT_WRITTEN", "the file changed")
        os.truncate(path, size)
        need(os.path.getsize(path) == size, "HEAD_NOT_WRITTEN", "the file was not shortened")
    except (OSError, LedgerError) as e:
        raise LedgerError("HEAD_NOT_WRITTEN",
                          "%s: seq %d may be in the ledger; read it before appending again (%s; then %s)" % (path, seq, cause, e))


def append_row(path, row):
    """Append one hash-chained row under an exclusive lock, refusing to build
    on a chain that does not verify. Also saves the new head (seq + sha) in a
    side file `<path>.head`, so a dropped tail or a full rewrite is caught by
    verify_chain. Returns the row. A row that JSON cannot hold (BAD_ROW) or
    that uses seq, prev_sha or row_sha (RESERVED_KEY) is refused. If the
    row or the head cannot be written, the row is taken out again and
    WRITE_BLOCKED means nothing was added; HEAD_NOT_WRITTEN means it could
    not be taken out. LOCK_LOST means this writer stood still for so long (or
    the clock jumped) that another one took its lock; nothing was added."""
    lost = "%s: another writer took the lock over, or the lock file cannot be read; nothing was added" % path
    out = stored_form(row)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with FileLock(path + ".lock") as lock:
        rows, saved = [], None
        if os.path.exists(path) or os.path.exists(_anchor_path(path)):     # else: the first row
            ok, bad, why = _look(path, rows)
            need(ok, "CHAIN_BROKEN", "%s row %s: %s" % (path, bad, why))
            saved = read_anchor(path)
        prev = rows[-1]["row_sha"] if rows else ZERO
        if rows and (saved is None or saved[0] < len(rows)):
            need(lock.still_mine(), "LOCK_LOST", lost)
            # a writer died after its row. Without this, a second one that dies there leaves two rows without a head
            try:
                write_json_atomic(_anchor_path(path), {"seq": len(rows), "row_sha": prev})
            except OSError as e:
                raise LedgerError("WRITE_BLOCKED", "%s: %s" % (path, e))
        out["seq"] = len(rows) + 1
        out["prev_sha"] = prev
        out["row_sha"] = row_sha(prev, out)
        data = (_line(out) + "\n").encode("utf-8")
        size = os.path.getsize(path) if os.path.exists(path) else 0
        need(lock.still_mine(), "LOCK_LOST", lost)            # not in the try: there is nothing to take back yet
        try:
            with open(path, "ab") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            need(lock.still_mine(), "LOCK_LOST", "the lock was lost between the row and the head")     # else the head could go back
            write_json_atomic(_anchor_path(path), {"seq": out["seq"], "row_sha": out["row_sha"]})
        except (OSError, LedgerError) as e:
            _take_back(lock, path, size, data, out["seq"], e)
            if isinstance(e, LedgerError):
                raise
            raise LedgerError("WRITE_BLOCKED", "%s: %s" % (path, e))
    return out


LOOKS = 10


def verify_chain(path):
    """Returns (ok, first_bad_seq, reason). Catches an edited row, a reordered
    row, a dropped middle row, a wrong seq, a non-object or torn line, and
    (through the saved head in `<path>.head`) a dropped tail or a wholesale
    rewrite. A missing head file next to a non-empty chain is a failure, and
    so is a path with neither a ledger nor a head file.
    Takes no lock and may run beside a writer: what looks broken is looked at
    again if a writer was at work meanwhile, and if there is a lock file it
    waits up to 2 s for the writer before it says broken.
    first_bad_seq is the first place where the chain stops fitting: the row
    after an edited one, or the row that the head file names, if hashes were
    made again, and 0 if the file cannot be read as rows.
    Limits: one row added by hand at the end, with a right hash, is accepted,
    because it looks like a row whose writer died before the head. Someone who
    rewrites both files consistently is not caught. This is an integrity check
    against accidents and sloppy edits, not a signature."""
    return _verified_rows(path)[0]


def _verified_rows(path):
    """(what verify_chain returns, the rows it is about)"""
    for _ in range(LOOKS):
        writer, before, rows = os.path.exists(path + ".lock"), _state(path), []
        found = _look(path, rows)
        if found[0] or not _look_again(path, writer, before):
            break
    return found, rows


def _state(path):
    """Tells whether the ledger or its head file was written."""
    out = []
    for p in (path, _anchor_path(path)):
        try:
            s = os.stat(p)
            out.append((s.st_size, s.st_mtime_ns, s.st_ino))
        except OSError:
            out.append(None)
    return out


def _look_again(path, writer, before):
    """After a look that found a fault: true if a writer may have caused it, because there was a lock file
    before the look (writer) that is gone now, or the files are not as they were. While there is a lock
    file, wait up to 2 s for one of the two."""
    end = time.monotonic() + 2.0
    while True:
        writing = os.path.exists(path + ".lock")       # asked first: a writer that has just finished did change the files
        if _state(path) != before or (writer and not writing):
            return True
        if not writing or time.monotonic() > end:
            return False
        time.sleep(0.01)


def _look(path, rows):
    """verify_chain, looking at the files once. Puts the rows it read into the list rows."""
    prev = ZERO
    if not (os.path.exists(path) or os.path.exists(_anchor_path(path))):
        return False, 0, "no such ledger: %s" % path
    # The head before the rows: a row is always there before the head that names it, so rows added in between
    # do no harm. The other way round, the head could name a row that was not there yet when the rows were read.
    anchor = read_anchor(path)
    try:
        rows += read_rows(path)
    except Exception as e:
        return False, 0, "unreadable: %s" % e
    for i, r in enumerate(rows, start=1):
        if r.get("seq") != i:
            return False, i, "seq %r, expected %d" % (r.get("seq"), i)
        if r.get("prev_sha") != prev:
            return False, i, "prev_sha does not match the row before"
        if r.get("row_sha") != row_sha(prev, r):
            return False, i, "row_sha mismatch (row edited)"
        prev = r["row_sha"]
    if rows and anchor is None:
        return False, len(rows), "saved head file is missing or unreadable"
    if anchor is not None:
        seq, sha = anchor
        if seq < 1:
            return False, 0, "saved head file holds seq %d (a head is only ever written with seq >= 1)" % seq
        if len(rows) < seq:
            return False, len(rows) + 1, "tail dropped: saved head is seq %d, file has %d rows" % (seq, len(rows))
        if rows[seq - 1]["row_sha"] != sha:
            return False, seq, "row %d does not match the saved head (chain rewritten)" % seq
        if len(rows) > seq + 1:
            return False, seq + 1, "rows beyond the saved head (appended outside append_row)"
    return True, 0, "ok (%d rows)" % len(rows)


def head(path):
    """(number of rows, newest row_sha), without verifying. (0, ZERO) is an existing empty ledger;
    (0, "missing") means there is no ledger file, (0, "unreadable") that it cannot be read."""
    if not os.path.exists(path):
        return (0, "missing")
    try:
        rows = read_rows(path)
    except (LedgerError, OSError, ValueError):
        return (0, "unreadable")
    return (len(rows), rows[-1].get("row_sha", "unreadable") if rows else ZERO)


def _anchor_arg(text):
    seq, _, sha = text.strip().partition(":")
    sha = sha.lower()
    if not (seq.isascii() and seq.isdigit() and int(seq) >= 1 and len(sha) == 64 and set(sha) <= set("0123456789abcdef")):
        import argparse
        raise argparse.ArgumentTypeError("expected SEQ:SHA, as printed by head")
    return int(seq), sha


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="ledgerchain", description="Verify or append to a hash-chained JSONL ledger.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify", help="exit 0 if the chain and saved head verify, 1 otherwise")
    v.add_argument("path")
    v.add_argument("--expect", type=_anchor_arg, metavar="SEQ:SHA",
                   help="also fail unless row SEQ still has this row_sha (a value printed by head)")
    h = sub.add_parser("head", help="verify, then print the newest row as SEQ:SHA, to keep somewhere else")
    h.add_argument("path")
    a = sub.add_parser("append", help="append one row given as a JSON object string")
    a.add_argument("path")
    a.add_argument("row_json")
    ns = ap.parse_args(argv)
    if ns.cmd in ("verify", "head"):
        if not (os.path.exists(ns.path) or os.path.exists(_anchor_path(ns.path))):
            print("BROKEN no such ledger: %s" % ns.path)
            return 1
        (ok, bad, why), rows = _verified_rows(ns.path)
        if ok and ns.cmd == "verify" and ns.expect:
            seq, sha = ns.expect
            if len(rows) < seq:
                ok, bad, why = False, seq, "expected row %d is gone, file has %d rows" % (seq, len(rows))
            elif rows[seq - 1]["row_sha"] != sha:
                ok, bad, why = False, seq, "row %d is not the row you expected (history rewritten)" % seq
        if ok and ns.cmd == "head":
            if not rows:
                print("BROKEN row 0: no rows yet, so there is no head to keep")
                return 1
            print("%d:%s" % (len(rows), rows[-1]["row_sha"]))
            return 0
        print(("OK " if ok else "BROKEN row %s: " % bad) + why)
        return 0 if ok else 1
    try:
        row = json.loads(ns.row_json, object_pairs_hook=_no_repeats)
        out = append_row(ns.path, row)
    except (ValueError, LedgerError) as e:
        print("REFUSED %s" % e)
        return 1
    print("appended seq %d row_sha %s" % (out["seq"], out["row_sha"]))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
