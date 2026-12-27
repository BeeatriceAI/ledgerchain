# ledgerchain

[![tests](https://github.com/BeeatriceAI/ledgerchain/actions/workflows/tests.yml/badge.svg)](https://github.com/BeeatriceAI/ledgerchain/actions/workflows/tests.yml)
[![licence](https://img.shields.io/github/license/BeeatriceAI/ledgerchain)](LICENSE)

**What it is.** The library is called ledgerchain, is one Python file, and keeps a log as a text file with one JSON object per line. It only adds rows at the end, and each row holds a hash depending on the row before it. A second file, the head file, holds the number and the hash of the newest row. `verify` reads both files and names the first row that was edited, removed, put in another order or cut off at the end.

**Who it is for.** It is for people who run small automation on one machine, such as scheduled jobs, approvals and upload receipts. They want to know later whether the log file was changed. A database or a signing service is not what they want to run for that.

**What it does not do.** It finds changes and does not prevent them. It is not a signature, and a person who rewrites the ledger file and the head file together is not found unless you kept a copy of the head value in another place. It is made for one machine with a local disk.

<!-- facts: written by tools/facts.py, do not edit by hand -->
**Facts**, written by `python tools/facts.py` and checked by the tests: 96 tests; CI fails under 91% line and branch coverage of `ledgerchain.py`; CI runs the tests on Linux (Python 3.9, 3.12, 3.14) and Windows (Python 3.12); last release 0.2.0 on 2026-12-22; `main` is 0.3.0.dev0, not released; 24 defects and 20 guarantees listed, each held by a test.
<!-- /facts -->

## Try it

This works in a fresh clone, needs Python 3.9 or newer, and needs no install. The command writes three rows to a temporary ledger, checks it, changes one word in the file and checks again:

```console
$ python examples/demo.py
wrote 3 rows to a new ledger
verify: OK ok (3 rows)
changed one word in row 2 of the file: granted -> refused
verify: BROKEN row 2: row_sha mismatch (row edited)
```

Get the clone with `git clone https://github.com/BeeatriceAI/ledgerchain`, then `cd ledgerchain`. Run on 2026-12-27 in a fresh clone on Windows with Python 3.14.4, from PowerShell 5.1, from cmd and from Git Bash. The test suite runs this command and compares the output, on Linux and Windows.

## What it does not do, and what was never tested

This section lists what the tool does not do and what we never tested, and it comes before the rest on purpose.

- Not tamper-proof and not a signature: someone who rewrites the ledger and the head file consistently is not caught. Use it against accidents and sloppy edits, or keep the output of `ledgerchain head` somewhere you trust and check it with `verify --expect`. That catches a rewrite of rows up to the one you kept, not of rows added after it, and only if your copy is out of the writer's reach.
- Single machine, local filesystem. Network filesystems with weak `O_EXCL` semantics are not supported.
- Never tested: a network drive, a full disk, a power loss (a killed process is not a power loss), macOS.
- No Merkle proofs, no removal of secrets from rows, no database, no async API.
- Speed was never timed. Every append reads and checks the whole file first, so one append takes longer the longer the ledger is.
- `verify` takes no lock and may run beside writers. It looks again if a writer was at work, at most 10 times. Another program that opens the ledger or its head file so that nobody else can read them (some backup and virus tools on Windows do) can still make it say `unreadable`: run it again before you act on that. The Python function `head(path)` looks only once.
- `head` can print a row that a failing `append_row` then takes out; `verify --expect` with that value later reports a rewritten history. Keep a head only when no writer is running.
- A lock holder slower than the stale timeout (default 120 s) can lose its lock; hold it for seconds. The same happens if the clock jumps forward by more than that. `append_row` notices this and stops (`LOCK_LOST`), except in the instant between its last check and the write; if you use `FileLock` yourself, ask `still_mine()` before you write. If the clock is set back, a lock that a dead writer left behind takes that much longer to become stale.
- Use so far: as of 2026-12-27, we know of no user outside our studio. The repository has 0 stars and 0 forks, and no outside person has opened an issue. Our own production tools do not use this package, and the design came from an earlier private tool.

## Install and use

Install from GitHub:

```
pip install git+https://github.com/BeeatriceAI/ledgerchain
```

Or copy `ledgerchain.py`: one file, Python 3.9 or newer, no dependencies.

**This project is not on PyPI.** On PyPI the name `ledgerchain` belongs to another project that has nothing to do with this one. We saw this on 2026-12-27, and the command `pip install ledgerchain` installs that other project. After you install this project from GitHub, `pip index versions ledgerchain` shows the other project's 0.3.0 as the latest version. So `pip install --upgrade ledgerchain` would replace this code with the other project's code. If that can happen in your setup, copy the one file `ledgerchain.py` and do not use pip.

From Python:

```python
import ledgerchain as lc
lc.append_row("runs.jsonl", {"event": "job finished", "job": "demo-1"})
ok, bad_seq, why = lc.verify_chain("runs.jsonl")
```

`verify_chain` returns `False` for a path with neither a ledger nor a head file.

From the command line. The fourth command changes one word in the file:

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

`verify` exits 0 for OK and 1 for BROKEN. `append` exits 1 when it prints `REFUSED`. After `pip install`, write `ledgerchain` for `python ledgerchain.py`.

The quotes above are for bash. Windows PowerShell 5.1 and cmd take the inner quotes away, and `append` then stops with a usage error. There, put `\"` for every inner quote (both run here on 2026-12-27; PowerShell 7 was not tried):

```
python ledgerchain.py append runs.jsonl '{\"event\": \"upload finished\"}'     # Windows PowerShell 5.1
python ledgerchain.py append runs.jsonl "{\"event\": \"upload finished\"}"     # cmd
```

Before the fourth command, `runs.jsonl` held exactly these two lines (keys are sorted; `seq`, `prev_sha` and `row_sha` are added by the library):

```
{"bytes": 1024, "event": "upload finished", "job": "demo-1", "prev_sha": "0000000000000000000000000000000000000000000000000000000000000000", "row_sha": "73a51ad9164a8e0621ed1a16a0497987a5a51c2c26309dd033e485c76289edbb", "seq": 1}
{"by": "example-operator", "event": "approval granted", "job": "demo-1", "prev_sha": "73a51ad9164a8e0621ed1a16a0497987a5a51c2c26309dd033e485c76289edbb", "row_sha": "90267e5c20fcb2c98ce9bd4a4443b3c50cfb9f3130baf2cd7c5bc3ce252fdd14", "seq": 2}
```

and `runs.jsonl.head` held the number and hash of the newest row:

```
{
  "seq": 2,
  "row_sha": "90267e5c20fcb2c98ce9bd4a4443b3c50cfb9f3130baf2cd7c5bc3ce252fdd14"
}
```

You can count the hashes again yourself: the formula is the first line of the next section.

To keep the head somewhere else, print it, store the line, and check it later:

```
ledgerchain head runs.jsonl                      # prints SEQ:SHA
ledgerchain verify runs.jsonl --expect SEQ:SHA   # exit 1 if that row is gone or differs
```

## How it works

- Row hash: `row_sha = sha256(prev_sha + ":" + canonical_json(row without prev_sha/row_sha))`, with `seq` counting from 1.
- `<ledger>.head` stores the newest `(seq, row_sha)`, so a dropped tail or a wholesale rewrite is caught, not only edits in the middle.
- `append_row` takes a lock file (`O_CREAT|O_EXCL`, unique token; one contender at a time may remove a stale lock, after checking its age again), **verifies the whole chain first and refuses to build on a broken one** (`CHAIN_BROKEN`), then appends, fsyncs and rewrites the head atomically.
- A torn line, a non-object line, a missing last newline, a repeated key, or any line that is not in exactly the form `append_row` writes is an error (`BAD_ROW`), never skipped silently. Empty lines and white space at the ends of a line are ignored.
- The hash is taken over the row as it is stored. A row that JSON cannot hold, or that is nested more than 100 levels deep, is refused (`BAD_ROW`), and so is a row that uses `seq`, `prev_sha` or `row_sha` (`RESERVED_KEY`).
- If `append_row` cannot write the head file (on Windows, a reader holding it), it takes the row out again and raises `WRITE_BLOCKED`, so trying again stores it once. If the row cannot be taken out it raises `HEAD_NOT_WRITTEN`: read the ledger before appending again. A process killed or interrupted (Ctrl-C) between the two writes still leaves the row; see the table below.
- If a writer loses its lock before it writes, `append_row` raises `LOCK_LOST`: nothing was added, and trying again is safe.
- `head(path)` returns `(rows, row_sha)` without verifying; `(0, "missing")` if there is no ledger file.
- `write_json_atomic` writes a temp file and replaces it, retrying on Windows sharing violations.

## When something went wrong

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
| A row was edited | `BROKEN row 2: row_sha mismatch (row edited)` (the last line of `examples/demo.py`) | HOLD. Compare against a backup |
| A line was rewritten with the same values (repeated key, other spacing) | `BROKEN row 0: unreadable: BAD_ROW: ...` with the line number and `repeated key in a JSON object` or `not in the form append_row writes (edited?)` | HOLD. Compare against a backup |
| A lock file was left behind by a dead writer, younger than 120 s | `append` waits about 10 s, then `REFUSED LOCK_TIMEOUT: <name>.lock` | Wait. Check that no writer is running; after 120 s the next `append` takes the stale lock over by itself. Do not delete the lock while a writer might be alive |
| A writer stood still for more than 120 s and another one took its lock over | `append`: `REFUSED LOCK_LOST: <name>: another writer took the lock over, or the lock file cannot be read; nothing was added` (checked by test on 2026-12-27) | Append again |
| A lock file older than 120 s | The next `append` takes it over and succeeds | None |
| No ledger and no head file at that path | `verify`: `BROKEN no such ledger: <name>`; `verify_chain`: `(False, 0, 'no such ledger: <name>')` | Check the path |
| A process died during the takeover of a stale lock (`<name>.lock.takeover` left behind) | `append` waits about 10 s, then `REFUSED LOCK_TIMEOUT`; once the file is older than 120 s the message names it (checked by test on 2026-12-23) | Check that no writer is running, then delete the `.takeover` file |
| A leftover temporary head file (`<name>.head.tmp-...`) | `verify`: OK; it is ignored | None; remove it later when no writer is running |

Limits of this table: it covers the failures above, run one at a time on one machine. A crash on a network drive or a full disk was not tested. The table itself was run on Windows; the test suite covers the same failures on Linux.

## Check it yourself

Every count and measurement in this README comes from one of two places. In one place, a script writes it from the files of this repository, and the tests fail when it is out of date. In the other place, it is copied from a kept output file, and one command makes a new one on your machine. Numbers that nobody could count again were removed, and CORRECTIONS.md lists them.

| Claim | Command | Where the kept copy is |
|---|---|---|
| The facts line above is current | `python tools/facts.py --check` | this README |
| The tests pass | `python -I -B -m unittest discover -s tests` | every [CI run](https://github.com/BeeatriceAI/ledgerchain/actions/workflows/tests.yml) |
| Each listed defect is caught by its test | `python tools/revert_check.py`, and with `--history` | [DEFECTS.md](DEFECTS.md), `tests/defects.json` |
| Each guarantee is held by its test | `python -m unittest discover -s tests -p test_guarantees.py` | [GUARANTEES.md](GUARANTEES.md), `tests/guarantees.json` |
| Line and branch coverage of `ledgerchain.py` is over the floor | the `coverage` job in `.github/workflows/tests.yml` | the summary of every CI run |
| Killed writers lose no reported row, writers at once lose none, changed files are found | `python tools/receipts.py` | `receipts/`, and the summary of every CI run |

The tests cover: edited, dropped and reordered rows, every single flipped byte of a small ledger, a missing head, torn lines, repeated keys and other rewrites that keep the values, refusal to append on a broken chain, several threads and several separate processes writing at once, stale, live, lost and blocked locks, `verify` beside a writer, crashes in a row, rows nested too deep, two contenders for one stale lock, atomic writes, the CLI and the commands in this README.

Coverage says which lines ran, not that each is checked. The proofs for defects and guarantees show that the tests notice those faults, nothing more.

`receipts/2026-12-27-windows-python3.14.txt`, whole and unchanged. It is one run on a Windows PC that was busy with other work:

```
Python 3.14.4 on win32

40 writers killed at random moments
  verified: 40
  refused: 0
  acknowledged rows: 422
  acknowledged rows missing from the file: 0
  next append failed: 0

writers at once
  writers: 8
  writers that failed: 0
  rows expected: 400
  rows stored: 400
  verifies: True
  LOCK_TIMEOUT refusals, then retried: 0
  longest time for one append, seconds: 2.57

changes made to the files
  one value edited: found
  middle row removed: found
  two rows swapped: found
  last row removed: found
  last row half written: found
  two forged rows with right hashes: found
  head file deleted: found
  ledger and head rewritten together (documented limit): not found
  the same, checked against a head kept elsewhere: found

all results as expected
```

The numbers of kills, writers and rows are settings of the tool. The times will differ on your machine. Waiting writers have no queue, so under heavier contention a writer can be refused with `LOCK_TIMEOUT` and must try again.

## Mistakes and corrections

DEFECTS.md lists every defect found so far, and each defect has its fixing commit and the test that fails without the fix. CORRECTIONS.md lists what this repository said that was wrong or that nobody could check. The file CHANGELOG.md says what each fix changes for a user.

[DEFECTS.md](DEFECTS.md) · [CORRECTIONS.md](CORRECTIONS.md) · [CHANGELOG.md](CHANGELOG.md)

## Before a ledger leaves your machine

The ledger only grows and every row is kept, so anything you write into it stays there. Go through this list before you give a ledger to someone else.

- No secrets: no passwords, tokens, API keys or bearer headers in any field.
- No personal data: use job IDs and role names, not people's names or emails.
- No machine details: no file paths, home folders, hostnames, IP addresses or share names. Store a short ID instead.
- No prompt, response or document text: store a hash and a length, not the content. Do not hash a short or guessable secret; a hash of a guessable value can be guessed.
- Publish the ledger together with its `.head` file, and leave the `.lock` file out.
- Search the file for your user name, host names, addresses and email patterns before sharing it.
- Use synthetic rows like the ones above for docs, issues and tests.

## How this is made

- Written by AI coding agents, directed by the owner, who is one person.
- Checked by CI on every pull request, and by a second agent session where the pull request says so.
- No person outside the project has reviewed the code.

The full statement is in [HOW-THIS-IS-MADE.md](HOW-THIS-IS-MADE.md).

## Related projects

[postgate](https://github.com/BeeatriceAI/postgate) · [benchgate](https://github.com/BeeatriceAI/benchgate) · [genesis-recipes](https://github.com/BeeatriceAI/genesis-recipes)<br>
[ledgerchain](https://github.com/BeeatriceAI/ledgerchain) · [agentic-lab-playbook](https://github.com/danielargudin/agentic-lab-playbook) · [Qwen4-35B-A3B GGUF](https://huggingface.co/rafikiaos/Qwen4-35B-A3B-GGUF-noimatrix)

## Licence

Apache-2.0: [LICENSE](LICENSE), [NOTICE](NOTICE). How to report a security problem: [SECURITY.md](SECURITY.md). How to send a change: [CONTRIBUTING.md](CONTRIBUTING.md).
