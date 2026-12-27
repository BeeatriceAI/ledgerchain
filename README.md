# ledgerchain

[![tests](https://github.com/BeeatriceAI/ledgerchain/actions/workflows/tests.yml/badge.svg)](https://github.com/BeeatriceAI/ledgerchain/actions/workflows/tests.yml)
[![licence](https://img.shields.io/github/license/BeeatriceAI/ledgerchain)](LICENSE)

**What it is.** ledgerchain is one Python file that keeps a log in a text file. Each line in that file holds one JSON object, and we call that object a row. Rows are only added at the end, and each row holds a hash that depends on the row before it. A second file, the head file, holds the number and the hash of the newest row. The command `verify` reads both files and says if they still fit, or reports the first place where they stop fitting.

**Who it is for.** It is for people who run small automation on one machine, such as scheduled jobs, approvals and upload receipts. They want to know later whether the log file was changed. A database or a signing service is not what they want to run for that.

**What it does not do.** It finds changes and does not prevent them, and it does not say who wrote a row. Anyone who can write to the file can add one row with a right hash at the end. `verify` accepts that row, and it does not find a rewrite of the ledger file and the head file together. You find such a rewrite only if you kept a copy of the head value in another place. It is not a signature, and it is made for one machine with a local disk.

<!-- facts: written by tools/facts.py, do not edit by hand -->
**Facts**, written by `python tools/facts.py` and checked by the tests: 103 tests; CI measures 93% line and branch coverage of `ledgerchain.py` and fails under 91%; CI runs the tests on Linux (Python 3.9, 3.12, 3.14) and Windows (Python 3.11, 3.12); last release 0.2.0 on 2026-12-22; `main` is 0.3.0.dev0, not released; 25 defects listed, 20 of them fixed only on `main`, after that release; 20 guarantees; a test holds each defect and each guarantee.
<!-- /facts -->

## Try it

This needs Python 3.9 or newer and no install. The last line writes three rows to a temporary ledger, checks it, changes one word in the file and checks again. Where Python is called `python3`, write that.

```
git clone https://github.com/BeeatriceAI/ledgerchain
cd ledgerchain
python examples/demo.py
```

It prints:

```console
$ python examples/demo.py
wrote 3 rows to a new ledger
verify: OK ok (3 rows)
changed one word in row 2 of the file: granted -> refused
verify: BROKEN row 2: row_sha mismatch (row edited)
```

The test suite runs this command and compares the output, on Linux and Windows.

## What it does not do, and what was never tested

- **It does not say who wrote a row.** One row added by hand at the end with a right hash passes `verify`, and the next `append` builds on it. The tool cannot tell such a row from a row whose writer died before it wrote the head file. You find it only if you compare the number of rows with a number you kept in another place. Two or more such rows added at once are found.
- **It is not a signature.** Someone who rewrites the ledger and the head file together is not found. Keep the output of `ledgerchain head` where the writer cannot change it, and check it with `verify --expect`. That finds a rewrite of rows up to the one you kept, not of rows added after it.
- One machine and a local disk. Network drives with weak `O_EXCL` behaviour are not supported.
- **Never tested:** a network drive, a full disk, a power loss (a killed process is not a power loss), macOS.
- **Speed was never timed.** Every append reads and checks the whole file first, so it takes longer the longer the ledger is.
- `verify` takes no lock and may run beside writers. A program that opens the ledger or its head file so that nobody else can read them (some backup and virus tools on Windows) can make it say `unreadable`: run it again before you act on that.
- Keep a head only when no writer is running. `head` can print a row that a failing `append_row` then takes out again.
- A writer that stands still for more than 120 s can lose its lock. `append_row` notices this and stops (`LOCK_LOST`), except in the instant between its last check and the write. Setting the clock forward has the same effect; setting it back makes a lock that a dead writer left stay longer.
- No Merkle proofs, no removal of secrets from rows, no database, no async API.
- **Use so far:** as of 2026-12-27, we know of no user outside our studio. Our own production tools do not use this package; the design came from an earlier private tool.

## Install and use

```
pip install git+https://github.com/BeeatriceAI/ledgerchain
```

Or copy `ledgerchain.py`: one file, no dependencies.

**Use `main`, not the release.** The last release, 0.2.0, does not have most of the fixes in [DEFECTS.md](DEFECTS.md); the facts line at the top has the count. One example is that in 0.2.0, two crashes in a row can lock a ledger for good. Install from `main`, as shown here, until there is a newer release.

**This project is not on PyPI.** The name `ledgerchain` on PyPI belongs to [a different project by another author](https://pypi.org/project/ledgerchain/), for a similar purpose. The command `pip install ledgerchain` installs that other project. If you run `pip install --upgrade ledgerchain` later, it can replace this one. We saw this on 2026-12-27, and if that can happen in your setup, copy the one file `ledgerchain.py` and do not use pip.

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

## If `verify` says BROKEN

If `verify` says BROKEN, stop every writer, copy the ledger and its head file somewhere safe, and change nothing by hand. [WHEN-SOMETHING-WENT-WRONG.md](WHEN-SOMETHING-WENT-WRONG.md) lists the states we know, what the tools print in each, and the safe action. A test makes each state and compares the messages.

## How it works

- Row hash: `row_sha = sha256(prev_sha + ":" + canonical_json(row without prev_sha/row_sha))`, with `seq` counting from 1.
- `<ledger>.head` stores the newest `(seq, row_sha)`, so rows cut off at the end, or a rewrite of the ledger file alone, are found too.
- `append_row` takes a lock file (`O_CREAT|O_EXCL`, unique token; one contender at a time may remove a stale lock, after checking its age again), **verifies the whole chain first and refuses to build on a broken one** (`CHAIN_BROKEN`), then appends, fsyncs and rewrites the head atomically.
- A torn line, a non-object line, a missing last newline, a repeated key, or any line that is not in exactly the form `append_row` writes is an error (`BAD_ROW`), never skipped silently. Empty lines and white space at the ends of a line are ignored.
- The hash is taken over the row as it is stored. A row that JSON cannot hold, or that is nested more than 100 levels deep, is refused (`BAD_ROW`), and so is a row that uses `seq`, `prev_sha` or `row_sha` (`RESERVED_KEY`).
- If `append_row` cannot write the head file (on Windows, a reader holding it), it takes the row out again and raises `WRITE_BLOCKED`, so trying again stores it once. If the row cannot be taken out it raises `HEAD_NOT_WRITTEN`: read the ledger before appending again. A process killed or interrupted (Ctrl-C) between the two writes still leaves the row, and the next append writes the missing head.
- If a writer loses its lock before it writes, `append_row` raises `LOCK_LOST`: nothing was added, and trying again is safe.
- `head(path)` returns `(rows, row_sha)` without verifying; `(0, "missing")` if there is no ledger file.
- `write_json_atomic` writes a temp file and replaces it, retrying on Windows sharing violations.

## Check it yourself

A script writes the facts line from the files of this repository. The tests fail when the facts line is out of date. The other measurements, below, are copied from a kept output file, and one command makes a new output on your machine. Numbers that nobody could count again were removed, and [CORRECTIONS.md](CORRECTIONS.md) lists them.

| Claim | Command | Where the kept copy is |
|---|---|---|
| The facts line above is current | `python tools/facts.py --check` | this README |
| The tests pass | `python -I -B -m unittest discover -s tests` | every [CI run](https://github.com/BeeatriceAI/ledgerchain/actions/workflows/tests.yml) |
| Each listed defect is caught by its test | `python tools/revert_check.py`, and with `--history` | [DEFECTS.md](DEFECTS.md), `tests/defects.json` |
| The last release has the fixes that are listed for it, and not the others | `python tools/revert_check.py --release` | [DEFECTS.md](DEFECTS.md), column "In release" |
| Each guarantee is held by its test | `python -m unittest discover -s tests -p test_guarantees.py` | [GUARANTEES.md](GUARANTEES.md), `tests/guarantees.json` |
| The tools print what the recovery table says | `python -m unittest discover -s tests -p test_recovery.py` | [WHEN-SOMETHING-WENT-WRONG.md](WHEN-SOMETHING-WENT-WRONG.md) |
| What was corrected stood here in the version named, and is gone | `python -m unittest discover -s tests -p test_corrections.py` | [CORRECTIONS.md](CORRECTIONS.md), `tests/corrections.json` |
| Coverage is what the facts line says, to 1 point | the `coverage` job in `.github/workflows/tests.yml` | the summary of every CI run |
| Killed writers lose no reported row, writers at once lose none, changed files are found except for two limits | `python tools/receipts.py` | `receipts/`, and the summary of every CI run |

Coverage says which lines ran, not that each is checked. The proofs for defects and guarantees show that the tests notice those faults, nothing more.

`receipts/2026-12-27-windows-python3.14.txt`, whole and unchanged. It is one run on a Windows PC that was busy with other work:

```
Python 3.14.4 on win32

40 writers killed at random moments
  verified: 40
  refused: 0
  acknowledged rows: 418
  acknowledged rows missing from the file: 0
  next append failed: 0

writers at once
  writers: 8
  writers that failed: 0
  rows expected: 400
  rows stored: 400
  verifies: True
  LOCK_TIMEOUT refusals, then retried: 0
  longest time for one append, seconds: 2.46

changes made to the files
  one value edited: found
  middle row removed: found
  two rows swapped: found
  last row removed: found
  last row half written: found
  two forged rows with right hashes: found
  one forged row with a right hash (documented limit): not found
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

Every row is kept, so anything you write into a ledger stays there.

- No passwords, tokens or keys, no names or e-mail addresses, no file paths, host names or IP addresses. Store a job ID or a role name.
- For a prompt, a response or a document, store a hash and a length. Do not hash a short or guessable secret: it can be guessed.
- Give the `.head` file along with the ledger, and leave the `.lock` file out.

## How this is made

- Written by AI coding agents (Anthropic Claude models), directed by the owner, who is one person. A local Qwen model worded some of the explaining sentences.
- Checked by CI on every pull request, and by a second agent session where the pull request says so.
- No person outside the project has reviewed the code.

The full statement is in [HOW-THIS-IS-MADE.md](HOW-THIS-IS-MADE.md).

## Related projects

[postgate](https://github.com/BeeatriceAI/postgate) · [benchgate](https://github.com/BeeatriceAI/benchgate) · [genesis-recipes](https://github.com/BeeatriceAI/genesis-recipes)<br>
[ledgerchain](https://github.com/BeeatriceAI/ledgerchain) · [agentic-lab-playbook](https://github.com/danielargudin/agentic-lab-playbook) · [Qwen4-35B-A3B GGUF](https://huggingface.co/rafikiaos/Qwen4-35B-A3B-GGUF-noimatrix)

## Licence

Apache-2.0: [LICENSE](LICENSE), [NOTICE](NOTICE). How to report a security problem: [SECURITY.md](SECURITY.md). How to send a change: [CONTRIBUTING.md](CONTRIBUTING.md).
