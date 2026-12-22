# Changelog

## 0.2.0 - 2026-12-22 (first tagged release)
The row hash is unchanged: ledgers written by 0.1.0 still verify.
- Fixed: a row with nested integer keys (`{"counts": {9: 1, 10: 2}}`) was written with a hash that never verified again, which blocked the ledger.
- Fixed: when two processes found the same stale lock, the second could delete the first one's new lock, so both wrote at once.
- Fixed: a lost or damaged last newline passed `verify`, and the next append then joined two rows on one line.
- Fixed: a line edited so that JSON still gives the same values (a key repeated with another value in front, other spacing) passed `verify`. The stored text must now be exactly what `append_row` writes.
- Fixed: `ledgerchain verify` said OK for a path that does not exist.
- Changed: a row that uses `seq`, `prev_sha` or `row_sha` is refused (`RESERVED_KEY`); before, the value was silently replaced.
- Changed: a row that JSON cannot hold (NaN, objects, broken Unicode) is refused with `BAD_ROW` before anything is written.
- Added: `ledgerchain` command, CI on Linux, Windows and macOS, tests that run the README commands, SECURITY.md, CONTRIBUTING.md, issue templates.

## 0.1.0 - 2026-12-18 (never tagged)
- First public packaging of code that ran in a private home lab. Rewritten to remove internal paths, names and dependencies; tests added.
- README: work-in-progress note and crash and recovery decision table, then a synthetic receipt example and privacy checklist.
