# ledgerchain

A small append-only JSONL ledger for job queues, approval trails and run receipts. Every row is hash-chained to the one before it, the newest row is also saved in a side "head" file, appends happen under an exclusive lock, and JSON state files are written atomically. One Python file, standard library only, tested on Windows and designed to also work on POSIX.

## Problem

Small automation systems keep their history in a text file: "job 7 started", "approval granted", "receipt for upload". Three things go wrong: two processes append at once and interleave; a crash leaves a half-written line; somebody (or some script) edits, reorders or truncates the file and nothing notices. You do not always want a database or a signing service for that.

## Design

- Row hash: `row_sha = sha256(prev_sha + ":" + canonical_json(row without prev_sha/row_sha))`, with `seq` counting from 1.
- `<ledger>.head` stores the newest `(seq, row_sha)`, so a dropped tail or a wholesale rewrite is caught, not only edits in the middle.
- `append_row` takes a lock file (`O_CREAT|O_EXCL`, unique token, stale locks taken over by atomic rename), **verifies the whole chain first and refuses to build on a broken one** (`CHAIN_BROKEN`), then appends, fsyncs and rewrites the head atomically.
- A torn or non-object line is an error (`BAD_ROW`), never skipped silently.
- `write_json_atomic` writes a temp file and replaces it, retrying on Windows sharing violations.

## Install

```
pip install .            # or just copy ledgerchain.py
```

## Use

```python
import ledgerchain as lc
lc.append_row("runs.jsonl", {"event": "job finished", "job": "demo-1"})
ok, bad_seq, why = lc.verify_chain("runs.jsonl")
```

```
python ledgerchain.py append runs.jsonl '{"event": "hello"}'
python ledgerchain.py verify runs.jsonl        # exit 0 = ok, 1 = broken
python examples/demo.py                        # writes 3 rows, tampers with one, shows the failure
```

Output of `examples/demo.py` on the build machine:
`(True, 0, 'ok (3 rows)')` then `(False, 2, 'row_sha mismatch (row edited)')`.

Tests: `python -I -B -m unittest discover -s tests` (13 tests: edit, drop middle, drop tail, missing head, torn line, refusal to append on a broken chain, 8 concurrent writers, stale and live locks, atomic write, CLI).

## Measured results

None claimed. We have not benchmarked throughput. Every append re-verifies the whole file, so cost grows linearly with ledger length: this suits ledgers of thousands of rows, not millions.

## Limits

- Not tamper-proof and not a signature: someone who rewrites the ledger and the head file consistently is not caught. Use it against accidents and sloppy edits, or anchor the head hash somewhere you trust.
- A lock holder slower than the stale timeout (default 120 s) can lose its lock; hold it for seconds.
- Single machine, local filesystem. Network filesystems with weak `O_EXCL` semantics are not supported.

## Honest comparison

Hash-chained JSONL audit logs are a well-trodden idea and several Python packages already exist (a quick PyPI search on 2026-12-04 found, for example, `auditchain`, `waxseal`, `llm-audit-trail`, `arcaeon-ledger`, `immutable-logging`; we did not test them). Several of those add features we do **not** have: signing, secret redaction, Merkle roots, async APIs, database backends. What ledgerchain offers instead is small size (one file), the saved-head tail-truncation check, refusing to append to a broken chain, and a lock-and-atomic-write kit in the same file. If you need signatures or Merkle proofs, use one of those.

## License

Apache-2.0. See `HOW-THIS-IS-MADE.md` for how this was built.
