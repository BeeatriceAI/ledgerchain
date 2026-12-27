# ledgerchain

[![tests](https://github.com/BeeatriceAI/ledgerchain/actions/workflows/tests.yml/badge.svg)](https://github.com/BeeatriceAI/ledgerchain/actions/workflows/tests.yml)
[![licence](https://img.shields.io/github/license/BeeatriceAI/ledgerchain)](LICENSE)

ledgerchain keeps a record of queued jobs, approvals and completed runs in a JSONL file. Programs add new rows without changing earlier ones. Each row contains a hash linking it to the previous row, and a separate file records the latest entry.

An exclusive lock keeps programs from writing at the same time. JSON state files are updated atomically. The whole tool fits in one Python file, uses only the standard library and has been tested on Linux and Windows.

## In 30 seconds
If your programs keep a log of queued jobs, approvals or completed runs, you may need to know whether that history has changed. If someone edits a row, removes one or cuts the log short, `verify` identifies the affected row. It detects changes but cannot prevent them or catch someone who rewrites both files consistently. Try changing an approval below.

```console
$ python ledgerchain.py append runs.jsonl '{"event": "upload finished", "job": "demo-1", "bytes": 1024}'
appended seq 1 row_sha 73a51ad9164a8e0621ed1a16a0497987a5a51c2c26309dd033e485c76289edbb
$ python ledgerchain.py append runs.jsonl '{"event": "approval granted", "job": "demo-1", "by": "example-operator"}'
appended seq 2 row_sha 90267e5c20fcb2c98ce9bd4a4443b3c50cfb9f3130baf2cd7c5bc3ce252fdd14
$ python ledgerchain.py verify runs.jsonl
OK ok (2 rows)
$ python -c "p='runs.jsonl'; s=open(p).read().replace('granted', 'refused'); open(p, 'w').write(s)"
$ python ledgerchain.py verify runs.jsonl
BROKEN row 2: row_sha mismatch (row edited)
```

The fourth command edits one word in the file. `verify` exits 0 for OK and 1 for BROKEN. The quoting is for bash; in PowerShell use the Python API below. The test suite runs these commands and compares the output.

## Problem

Small automation systems keep their history in a text file: "job 7 started", "approval granted", "receipt for upload". Three things go wrong: two processes append at once and interleave; a crash leaves a half-written line; somebody (or some script) edits, reorders or truncates the file and nothing notices. You do not always want a database or a signing service for that.

## Design

- Row hash: `row_sha = sha256(prev_sha + ":" + canonical_json(row without prev_sha/row_sha))`, with `seq` counting from 1.
- `<ledger>.head` stores the newest `(seq, row_sha)`, so a dropped tail or a wholesale rewrite is caught, not only edits in the middle.
- `append_row` takes a lock file (`O_CREAT|O_EXCL`, unique token; one contender at a time may remove a stale lock, after checking its age again), **verifies the whole chain first and refuses to build on a broken one** (`CHAIN_BROKEN`), then appends, fsyncs and rewrites the head atomically.
- A torn line, a non-object line, a missing last newline, a repeated key, or any line that is not in exactly the form `append_row` writes is an error (`BAD_ROW`), never skipped silently. Empty lines and white space at the ends of a line are ignored.
- The hash is taken over the row as it is stored. A row that JSON cannot hold, or that is nested more than 100 levels deep, is refused (`BAD_ROW`), and so is a row that uses `seq`, `prev_sha` or `row_sha` (`RESERVED_KEY`).
- If `append_row` cannot write the head file (on Windows, a reader holding it), it takes the row out again and raises `WRITE_BLOCKED`, so trying again stores it once. If the row cannot be taken out it raises `HEAD_NOT_WRITTEN`: read the ledger before appending again. A process killed or interrupted (Ctrl-C) between the two writes still leaves the row; see the table below.
- If a writer loses its lock before it writes, `append_row` raises `LOCK_LOST`: nothing was added, and trying again is safe.
- `head(path)` returns `(rows, row_sha)` without verifying; `(0, "missing")` if there is no ledger file.
- `write_json_atomic` writes a temp file and replaces it, retrying on Windows sharing violations.

## Install

```
pip install git+https://github.com/BeeatriceAI/ledgerchain
```

Or copy `ledgerchain.py`: one file, Python 3.9 or newer, no dependencies.

## Use

```python
import ledgerchain as lc
lc.append_row("runs.jsonl", {"event": "job finished", "job": "demo-1"})
ok, bad_seq, why = lc.verify_chain("runs.jsonl")
```

`verify_chain` returns `False` for a path with neither a ledger nor a head file.

To keep the head somewhere else, print it, store the line, and check it later:

```
ledgerchain head runs.jsonl                      # prints SEQ:SHA
ledgerchain verify runs.jsonl --expect SEQ:SHA   # exit 1 if that row is gone or differs
```

```console
$ python examples/demo.py
(True, 0, 'ok (3 rows)')
(False, 2, 'row_sha mismatch (row edited)')
```

Tests: `python -I -B -m unittest discover -s tests`. They cover: edited, dropped and reordered rows, every single flipped byte of a three-row ledger, a missing head, torn lines, repeated keys and other rewrites that keep the values, refusal to append on a broken chain, 8 threads and 4 separate processes writing at once, stale, live, lost and blocked locks, `verify` beside a writer, crashes in a row, rows nested too deep, two contenders for one stale lock, atomic writes, the CLI and the README commands (91 tests). CI runs the tests on Linux (Python 3.9, 3.12, 3.14) and Windows (3.12). [DEFECTS.md](DEFECTS.md) lists past defects; `python tools/revert_check.py` undoes each fix in a temporary copy and checks that its test then fails. [GUARANTEES.md](GUARANTEES.md) names the test for each promise of the tool; a test takes each promise out of a copy of the code and requires the named test to fail.

Coverage: CI measures line and branch coverage of `ledgerchain.py` and fails under 88% (measured 90% on 2026-12-26, Windows, Python 3.14). The number says which lines ran, not that each is checked.

Receipts: `python tools/receipts.py` kills writers at random moments, lets several write at once and changes the files by hand, and prints what was found; CI puts the table in the run summary. In one run on 2026-12-26 (Windows, Python 3.14) no row that a killed writer had reported was lost in 40 kills, 8 writers stored all 400 rows, and a few waits ended in `LOCK_TIMEOUT` and were retried. Later that day the wait between lock attempts was changed from a fixed 0.05 s to a random 0.001 to 0.01 s: in two runs each on that machine, the longest wait for one append fell from 4.9 s to 2.1 s with 8 writers and from 11.6 s to 3.2 s with 16, and `LOCK_TIMEOUT` refusals with 16 writers fell from 3 to 0. Waiting writers still have no queue, so under heavier contention a writer can be refused and must try again. A killed process is not a power loss.

## Crash and recovery: what to do

The rule: **if `verify` says BROKEN, or you see anything not in this table, HOLD.** Stop every writer, copy the ledger and its `.head` file somewhere safe, and do not append, edit or delete rows by hand to "make it verify". Decide from the copy: restore a known-good backup, or keep the broken copy as evidence and start a new ledger whose first row records the old head hash.

Each row was reproduced on 2026-12-16, and the torn-line and missing-file rows again on 2026-12-22, with Python 3.14.4 on Windows against a two-row synthetic ledger, using the CLI (`verify` and `append`). The messages are the real ones.

| What happened | What the tools say | Safe action |
|---|---|---|
| Crash after the row was written but before the head file was updated (head is exactly one row behind) | `verify`: `OK ok (3 rows)`. The next `append` succeeds, writes the missing head, then seq 4 and its head | None. Appending is safe; this one state is repaired by the next append, also if it happens again and again (checked by test on 2026-12-27) |
| One row added by hand past `append_row`, with the right hashes | The same as the row above: `verify` says OK, and the next `append` takes it over as a row that a crashed writer left, also if that `append` then crashes. In copies from before 2026-12-27 such a crash still led to `BROKEN` | The tool cannot tell the two apart. If it matters who wrote a row, keep the output of `ledgerchain head` elsewhere and compare the number of rows |
| The same crash during the very first append (one row, no head file) | `verify`: `BROKEN row 1: saved head file is missing or unreadable`; `append` refuses (checked by test on 2026-12-27) | HOLD. It looks the same as a head file that somebody deleted. If you know that this was the first append, move the ledger file away, keep it, and append again |
| Crash mid-write left a torn last line | `verify`: `BROKEN row 0: unreadable: BAD_ROW: ...: no newline at the end (torn write?)`; `append`: `REFUSED CHAIN_BROKEN` | HOLD. Keep a copy, then restore a backup; do not trim the line and keep appending |
| Head file missing | `BROKEN row 2: saved head file is missing or unreadable`; `append` refuses | HOLD. Recreate the head only after comparing the last `row_sha` with a copy you trust |
| Tail rows dropped (file shorter than the head says) | `BROKEN row 2: tail dropped: saved head is seq 2, file has 1 rows` | HOLD. Restore from backup |
| Two or more rows beyond the head (written outside `append_row`) | `BROKEN row 3: rows beyond the saved head (appended outside append_row)` | HOLD. Find out who wrote them. In copies from before 2026-12-27 (0.2.0 and older included), two crashes in a row between row and head also left this state |
| A row was edited | `BROKEN row 2: row_sha mismatch (row edited)` (this is the `examples/demo.py` output) | HOLD. Compare against a backup |
| A line was rewritten with the same values (repeated key, other spacing) | `BROKEN row 0: unreadable: BAD_ROW: ...` with the line number and `repeated key in a JSON object` or `not in the form append_row writes (edited?)` | HOLD. Compare against a backup |
| A lock file was left behind by a dead writer, younger than 120 s | `append` waits about 10 s, then `REFUSED LOCK_TIMEOUT: <name>.lock` | Wait. Check that no writer is running; after 120 s the next `append` takes the stale lock over by itself. Do not delete the lock while a writer might be alive |
| A writer stood still for more than 120 s and another one took its lock over | `append`: `REFUSED LOCK_LOST: <name>: another writer took the lock over, or the lock file cannot be read; nothing was added` (checked by test on 2026-12-27) | Append again |
| A lock file older than 120 s | The next `append` takes it over and succeeds | None |
| No ledger and no head file at that path | `verify`: `BROKEN no such ledger: <name>`; `verify_chain`: `(False, 0, 'no such ledger: <name>')` | Check the path |
| A process died during the takeover of a stale lock (`<name>.lock.takeover` left behind) | `append` waits about 10 s, then `REFUSED LOCK_TIMEOUT`; once the file is older than 120 s the message names it (checked by test on 2026-12-23) | Check that no writer is running, then delete the `.takeover` file |
| A leftover temporary head file (`<name>.head.tmp-...`) | `verify`: OK; it is ignored | None; remove it later when no writer is running |

Limits of this table: it covers the failures above, run one at a time on one machine. A crash on a network drive or a full disk was not tested. The table itself was run on Windows; the test suite covers the same failures on Linux.

## Receipt example and privacy checklist

A synthetic receipt, made on 2026-12-16 with these lines. Nothing here comes from a real job.

```python
import ledgerchain as lc
lc.append_row("receipts.jsonl", {"event": "upload finished", "job": "demo-1", "bytes": 1024})
lc.append_row("receipts.jsonl", {"event": "approval granted", "job": "demo-1", "by": "example-operator"})
```

`receipts.jsonl` then holds exactly two lines (keys are sorted; `seq`, `prev_sha` and `row_sha` are added by the library):

```
{"bytes": 1024, "event": "upload finished", "job": "demo-1", "prev_sha": "0000000000000000000000000000000000000000000000000000000000000000", "row_sha": "73a51ad9164a8e0621ed1a16a0497987a5a51c2c26309dd033e485c76289edbb", "seq": 1}
{"by": "example-operator", "event": "approval granted", "job": "demo-1", "prev_sha": "73a51ad9164a8e0621ed1a16a0497987a5a51c2c26309dd033e485c76289edbb", "row_sha": "90267e5c20fcb2c98ce9bd4a4443b3c50cfb9f3130baf2cd7c5bc3ce252fdd14", "seq": 2}
```

and `receipts.jsonl.head` holds the newest row's number and hash:

```
{
  "seq": 2,
  "row_sha": "90267e5c20fcb2c98ce9bd4a4443b3c50cfb9f3130baf2cd7c5bc3ce252fdd14"
}
```

`verify_chain("receipts.jsonl")` returns `(True, 0, 'ok (2 rows)')`. Change any field and the hashes no longer match.

**Privacy checklist before a ledger leaves your machine.** The ledger is append-only and every row is kept: anything you write into it stays there.

- No secrets: no passwords, tokens, API keys or bearer headers in any field.
- No personal data: use job IDs and role names, not people's names or emails.
- No machine details: no file paths, home folders, hostnames, IP addresses or share names. Store a short ID instead.
- No prompt, response or document text: store a hash and a length, not the content. Do not hash a short or guessable secret; a hash of a guessable value can be guessed.
- Publish the ledger together with its `.head` file, and leave the `.lock` file out.
- Search the file for your user name, host names, addresses and email patterns before sharing it.
- Use synthetic rows like the ones above for docs, issues and tests.

## Measured results

None claimed. We have not benchmarked throughput. Every append re-verifies the whole file, so cost grows linearly with ledger length: this suits ledgers of thousands of rows, not millions.

## Limits

- `verify` takes no lock and may run beside writers. It looks again if a writer was at work, at most 10 times. Another program that opens the ledger or its head file so that nobody else can read them (some backup and virus tools on Windows do) can still make it say `unreadable`: run it again before you act on that. The Python function `head(path)` looks only once.
- `head` can print a row that a failing `append_row` then takes out; `verify --expect` with that value later reports a rewritten history. Keep a head only when no writer is running.
- Not tamper-proof and not a signature: someone who rewrites the ledger and the head file consistently is not caught. Use it against accidents and sloppy edits, or keep the output of `ledgerchain head` somewhere you trust and check it with `verify --expect`. That catches a rewrite of rows up to the one you kept, not of rows added after it, and only if your copy is out of the writer's reach.
- A lock holder slower than the stale timeout (default 120 s) can lose its lock; hold it for seconds. The same happens if the clock jumps forward by more than that. `append_row` notices this and stops (`LOCK_LOST`), except in the instant between its last check and the write; if you use `FileLock` yourself, ask `still_mine()` before you write. If the clock is set back, a lock that a dead writer left behind takes that much longer to become stale.
- Single machine, local filesystem. Network filesystems with weak `O_EXCL` semantics are not supported.

## Honest comparison

Hash-chained JSONL audit logs are a well-trodden idea and several Python packages already exist (a quick PyPI search on 2026-12-04 found, for example, `auditchain`, `waxseal`, `llm-audit-trail`, `arcaeon-ledger`, `immutable-logging`; we did not test them). Several of those add features we do **not** have: signing, secret redaction, Merkle roots, async APIs, database backends. What ledgerchain offers instead is small size (one file), the saved-head tail-truncation check, refusing to append to a broken chain, and a lock-and-atomic-write kit in the same file. If you need signatures or Merkle proofs, use one of those.

## License

Apache-2.0. See `HOW-THIS-IS-MADE.md` for how this was built.

If this saved you time, please consider giving the repository a star.

## More from the same author

- [genesis-recipes](https://github.com/BeeatriceAI/genesis-recipes): local-LLM benchmark recipes
- [benchgate](https://github.com/BeeatriceAI/benchgate): gated LLM benchmark for shared servers
- [postgate](https://github.com/BeeatriceAI/postgate): pre-publish gate for social captions
- [agentic-lab-playbook](https://github.com/danielargudin/agentic-lab-playbook): rules, skills and tested tools from an agent-run studio
- [Qwen4-35B-A3B GGUF quantized models](https://huggingface.co/rafikiaos/Qwen4-35B-A3B-GGUF-noimatrix) on Hugging Face
- Built by the rafikiAOS studio: shop, music, books, apps at [rafikiaos.com](https://rafikiaos.com)

## Commit-email guard

`tools/commit_email_check.py` (standard library only) fails CI if a commit author, committer or tagger email is not a GitHub noreply address; the few exceptions are listed in `.commit-email-allow`. Local guard, which refuses the push before anything is sent: `cp tools/hooks/pre-push .git/hooks/pre-push`. It needs Python; without it the push is refused too. It looks at e-mail addresses only, not at the content of files. A merge of a signed tag copies the tag, tagger address included, into the merge commit (`mergetag`); neither the hook nor the check in CI reads that copy. The hook does not look at what a push replaces: with `--force`, a push over commits that somebody else pushed first goes through. `tests/test_commit_email_check.py` makes real pushes through the hook to a temporary folder (run on Linux and Windows, not on macOS).
