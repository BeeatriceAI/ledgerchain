# When something went wrong

The rule: **if `verify` says BROKEN, or you see anything not in this table, HOLD.** Stop every writer, copy the ledger and its `.head` file somewhere safe, and do not append, edit or delete rows by hand to "make it verify". Decide from the copy: restore a known-good backup, or keep the broken copy as evidence and start a new ledger whose first row records the old head hash.

`tests/test_recovery.py` makes each of these states with a ledger of two rows, runs `verify` and then `append`, and compares what they print with the two middle columns. CI does this on Linux and Windows for every pull request. `<name>` stands for the path of the ledger, `...` for any text.

| Id | What happened | `verify` says | The next `append` says | Safe action |
|---|---|---|---|---|
| crash-before-the-head | A writer died after its row and before the head file (the head is exactly one row behind) | `OK ok (3 rows)` | `appended seq 4 ...` | None. The next append writes the missing head first, also if this happens again and again |
| one-row-by-hand | One row was added at the end past `append_row`, with a right hash | `OK ok (3 rows)` | `appended seq 4 ...` | The tool cannot tell this from the row above. If it matters who wrote a row, keep the output of `ledgerchain head` elsewhere and compare the number of rows |
| crash-on-the-first-row | The same crash during the very first append (one row, no head file) | `BROKEN row 1: saved head file is missing or unreadable` | `REFUSED CHAIN_BROKEN: ...` | HOLD. It looks the same as a head file that somebody deleted. If you know that this was the first append, move the ledger file away, keep it, and append again |
| torn-last-line | A crash in the middle of a write left half a line | `BROKEN row 0: unreadable: BAD_ROW: <name>: no newline at the end (torn write?)` | `REFUSED CHAIN_BROKEN: ...` | HOLD. Keep a copy, then restore a backup; do not trim the line and keep appending |
| head-missing | The head file is gone | `BROKEN row 2: saved head file is missing or unreadable` | `REFUSED CHAIN_BROKEN: ...` | HOLD. Make the head again only after comparing the last `row_sha` with a copy you trust |
| tail-dropped | Rows at the end are gone | `BROKEN row 2: tail dropped: saved head is seq 2, file has 1 rows` | `REFUSED CHAIN_BROKEN: ...` | HOLD. Restore from backup |
| rows-beyond-the-head | Two or more rows were added past `append_row` | `BROKEN row 3: rows beyond the saved head (appended outside append_row)` | `REFUSED CHAIN_BROKEN: ...` | HOLD. Find out who wrote them. In copies from before 2026-12-27, release 0.2.0 included, two crashes in a row between row and head also left this state |
| row-edited | A value was changed | `BROKEN row 2: row_sha mismatch (row edited)` | `REFUSED CHAIN_BROKEN: ...` | HOLD. Compare against a backup |
| row-edited-and-hashed-again | A value was changed in row 1, and the hash of that row was made again | `BROKEN row 2: prev_sha does not match the row before` | `REFUSED CHAIN_BROKEN: ...` | HOLD. The named row is the first place that no longer fits, not always the edited one: look at the rows before it too |
| line-rewritten | A line was written again with the same values (other spacing, or a repeated key) | `BROKEN row 0: unreadable: BAD_ROW: <name> line 2 is not in the form append_row writes (edited?)` | `REFUSED CHAIN_BROKEN: ...` | HOLD. Compare against a backup. The message has the line number |
| young-lock | A dead writer left a lock file, younger than 120 s | `OK ok (2 rows)` | `REFUSED LOCK_TIMEOUT: <name>.lock` | Wait: `append` tries for 10 s. Check that no writer is running; after 120 s the next `append` takes the lock over by itself. Do not delete the lock while a writer might be alive |
| old-lock | The same, older than 120 s | `OK ok (2 rows)` | `appended seq 3 ...` | None |
| lost-lock | A writer stood still for more than 120 s, and another one took its lock over and added a row | `OK ok (3 rows)` | `REFUSED LOCK_LOST: <name>: another writer took the lock over, or the lock file cannot be read; nothing was added` | Append again. Here `verify` ran after the refused `append` |
| takeover-left | A process died while it took over an old lock and left `<name>.lock.takeover` | `OK ok (2 rows)` | `REFUSED LOCK_TIMEOUT: <name>.lock (<name>.lock.takeover was left behind; check that no writer is running, then delete it)` | What the message says. It names the file only when that is older than 120 s |
| no-ledger | There is no ledger and no head file at that path | `BROKEN no such ledger: <name>` | `appended seq 1 ...` | Check the path. A wrong path in `append` starts a new ledger there |
| temporary-head-left | A temporary head file was left behind (`<name>.head.tmp-...`) | `OK ok (2 rows)` | `appended seq 3 ...` | None; remove it later when no writer is running |

Limits of this table: one fault at a time, on a local disk. The crashes are made by writing the files as a crash leaves them; `python tools/receipts.py` kills real writers. A network drive, a full disk, a power loss and macOS were never tested.
