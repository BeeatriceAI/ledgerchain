# Changelog

## 0.3.0 - 2026-12-27
**Upgrade from 0.2.0.** In release 0.2.0, two crashes in a row can lock a ledger for good, `verify` can call a healthy ledger broken while a program appends to it, and `append_row` can report success although a value of the row was lost. Upgrading does not unlock a ledger that two such crashes already locked. More faults are listed below and in DEFECTS.md.

The row hash is unchanged: existing ledgers still verify.
- Changed: the README has a new order. What the tool does not do and what was never tested come right after the first command. The test count, the coverage floor, the platforms and the last release are written by `tools/facts.py`, and a test fails when they are out of date. Figures whose output was not kept are removed, the section that compared this tool with packages we never ran is removed, and the new CORRECTIONS.md lists what this repository said that was wrong; a test checks its rows against the git history. `receipts/` keeps the output of one run of `tools/receipts.py`.
- Changed: CI now fails under 91% line and branch coverage of `ledgerchain.py`, no longer under 88%, and it fails if the coverage in the README is more than 1 point away from the measured one. CI also runs the tests on Windows with Python 3.11.
- Changed: the recovery table has moved from the README to WHEN-SOMETHING-WENT-WRONG.md. A test now makes each state and compares the messages, on Linux and Windows.
- Changed: the README says on its first screen that one row added at the end by hand, with a right hash, passes `verify`. Before, that stood only in the recovery table. `tools/receipts.py` shows it too. Nothing changed in what `verify` accepts.
- Added: DEFECTS.md says when each defect was fixed and whether a release has the fix. `tools/revert_check.py --release` checks this against the last release.
- Changed: `examples/demo.py` prints what it does, line by line. `tools/receipts.py` no longer prints a stray `BROKEN` line above its table.
- Added to the README: this project is not on PyPI, and the name `ledgerchain` there belongs to another project. `pip install --upgrade ledgerchain` can replace this code with that one.
- **Fixed:** `verify` and `verify_chain` could call a healthy ledger BROKEN while a program was appending to it, mostly with `tail dropped`. In our tests beside a writer that never paused, that was 9 or 10 of 600 checks with 400 rows, and about half of the checks with 4000 rows (that output was not kept, so these two figures cannot be counted again). If a scheduled check has reported BROKEN once and OK afterwards, this can be why. Rows added during the check no longer count as damage, and `head` and `verify --expect` now use the rows that were checked, not a second reading. What you can notice: if a ledger is really broken and there is a lock file next to it, the answer can take a few seconds longer, because `verify` first gives the writer 2 seconds to finish.
- **Fixed:** two crashes in a row between the row and the head file locked the ledger for good (`rows beyond the saved head`, then `CHAIN_BROKEN`), although the README said that the next append repairs this. The next append now writes the missing head before it adds its row. A ledger that an older version left in this state stays refused, because it looks the same as rows added by hand: see the table in WHEN-SOMETHING-WENT-WRONG.md. A crash during the very first append also stays refused, and is in that table.
- **Fixed, new error code:** a writer that stood still for more than 120 s inside `append_row` (a laptop asleep, the clock set forward) could lose its lock to another writer and still write, which broke the chain for good. It now checks that the lock is still its own, right before the row and right before the head. `append_row` can therefore raise `LOCK_LOST`: nothing was added, try again. `LOCK_LOST` can also appear although no other writer took the lock: if another program keeps the lock file so that it cannot be read for 2 seconds (Windows), the writer cannot tell and stops. If the lock is lost after the row was written, it raises `HEAD_NOT_WRITTEN`, as before in such cases. This makes the gap very small but does not close it.
- **Fixed:** on Windows, another program that had the lock file open at the moment of release (a virus scanner, a backup) made it stay, and every writer got `LOCK_TIMEOUT` for up to two minutes. The release now tries for 2 seconds. The same holds for the `.takeover` file, which would have blocked takeovers until somebody deleted it.
- **Fixed, may need action:** on Python 3.11, `append_row` stored a row nested 938 or more levels deep, and `verify` then could not read it, so the ledger was refused for good (Python 3.13 and 3.14 did not show this). A row nested more than 100 levels deep is now refused with `BAD_ROW` before anything is written, on every Python. Rows of 101 levels or more that are already stored still verify; code that appends such rows must flatten them.
- **Fixed, may need action:** a Python dict with two keys that are one key in JSON (`{1: "a", "1": "b"}`) was stored with the second value only, and `append_row` reported success. It is now refused with `BAD_ROW` before anything is written. The command line already refused a repeated key.
- **Fixed:** if the clock was set back while a writer waited for the lock, it waited that much longer than `wait_s`. The time limit no longer uses the clock.
- Changed: a writer waiting for the lock now tries again after a random 0.001 to 0.01 s, not every 0.05 s, so it is refused with `LOCK_TIMEOUT` less often. The figures that stood in the README were taken out: their outputs were not kept (CORRECTIONS.md).
- Changed: `tools/receipts.py` also checks that reported rows are still in the file when the ledger is refused after a kill, and prints the longest time for one append.
- Added: `tools/receipts.py` (killed writers, writers at once, changed files) and line and branch coverage in CI. Measured limit, now in the README: under steady contention a writer can get `LOCK_TIMEOUT`.
- Changed: when a takeover file that was left behind blocks the lock, `LOCK_TIMEOUT` now names that file and says what to check. Code that reads `detail` as a bare path sees the extra words in this case.
- Fixed: the README said the suite has 60 tests; it had 70.
- Fixed: `append_row` could raise `WRITE_BLOCKED` after the row was written, so a retry stored it twice. The row is now taken out again; `HEAD_NOT_WRITTEN` is raised if that fails.
- Changed: `head()` returns `(0, "missing")` for a missing ledger file; before, the same answer as an empty chain.
- **Changed, may need action:** `verify_chain` returns `(False, 0, "no such ledger: ...")` for a path with neither a ledger nor a head file; before, it returned OK. Code that called it before the first `append_row` must treat a missing file itself. `append_row` still starts a new ledger.
- Fixed: two threads calling `write_json_atomic` on one path in the same millisecond used the same temporary file, and one failed.
- Added: `ledgerchain head PATH` and `ledgerchain verify PATH --expect SEQ:SHA`, to check the chain against a head hash kept somewhere else.
- Changed: private vulnerability reporting is switched on for this repository, and SECURITY.md links to the report form.
- Fixed: the commit e-mail check in CI looked only at tags for a pull request, because there is no local branch; it now checks HEAD too.
- Added: DEFECTS.md, and `tools/revert_check.py`, which undoes each listed fix and checks that its regression test then fails.
- Fixed: on Linux the pre-push hook never ran after the `cp` in the README, because the file was not marked as executable; git ignored it and pushed. If you installed it before, copy it again.
- Changed: the hook refuses the push when it finds no Python. Before, it said so and let the push through. `git push --no-verify` skips the hook.
- Changed: the version is `0.3.0`. The code after the 0.2.0 tag still called itself 0.2.0.
- Fixed: the pre-push hook refused every push if `python3` was only a placeholder that prints a hint, as Windows can have. It now takes the first of `python3` and `python` that really runs Python code. Copy the hook again to get this.
- Fixed: if somebody else had pushed first, the hook stopped with `bad object`. It now checks the whole history, and, without `--force`, git then says to fetch.
- Fixed: the hook did not look at the tagger address of an annotated tag that is pushed, only at commits. A tag with another address is refused now. Pull to get this: the installed hook uses the check in your current branch, so an older branch still has the old one. Tags that you pushed before were not checked by the hook; run `python tools/commit_email_check.py .` to check every tag in your clone.
- Added: GUARANTEES.md, a table of what the code promises and the test for each promise, checked by `tests/test_guarantees.py`. Three promises had no real test before: rows written past the head file, the repair after a crash before the head was written, and an old file staying whole when a write stops.
- Changed: for a tag with a disallowed address, `commit_email_check` says to make the tag again. Before, it said to rewrite commits.
- Added: two limits of the commit e-mail check are now written down (`mergetag`, `--force`).

## 0.2.0 - 2026-12-22 (first tagged release)
The row hash is unchanged: ledgers written by 0.1.0 still verify.
- Fixed: a row with nested integer keys (`{"counts": {9: 1, 10: 2}}`) was written with a hash that never verified again, which blocked the ledger.
- Fixed: when two processes found the same stale lock, the second could delete the first one's new lock, so both wrote at once.
- Fixed: a lost or damaged last newline passed `verify`, and the next append then joined two rows on one line.
- Fixed: a line edited so that JSON still gives the same values (a key repeated with another value in front, other spacing) passed `verify`. The stored text must now be exactly what `append_row` writes.
- Fixed: `ledgerchain verify` said OK for a path that does not exist.
- Changed: a row that uses `seq`, `prev_sha` or `row_sha` is refused (`RESERVED_KEY`); before, the value was silently replaced.
- Changed: a row that JSON cannot hold (NaN, objects, broken Unicode) is refused with `BAD_ROW` before anything is written.
- Added: `ledgerchain` command, CI on Linux and Windows, tests that run the README commands, SECURITY.md, CONTRIBUTING.md, issue templates.

## 0.1.0 - 2026-12-18 (never tagged)
- First public packaging of code that ran in a private home lab. Rewritten to remove internal paths, names and dependencies; tests added.
- README: work-in-progress note and crash and recovery decision table, then a synthetic receipt example and privacy checklist.
