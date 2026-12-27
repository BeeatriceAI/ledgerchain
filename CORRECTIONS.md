# Corrections

This table lists statements that stood in this repository and were wrong, or that nobody could check. Each row says what we said, what is true, and from when until when it stood. Defects in the code are in [DEFECTS.md](DEFECTS.md), not here.

| Id | What was said | Where | From | Until | What is true |
|---|---|---|---|---|---|
| names-the-affected-row | If someone edits a row, removes one or cuts the log short, `verify` identifies the affected row. | `README.md` | 2026-12-22 (`b2ac53a`) | 2026-12-27 (`fa4ae3d`, removed) | `verify` finds the change and names the first place where the chain stops fitting. If the hash of the edited row was made again, that is a later row; if the line was only written in another form, it says row 0 and the line number. |
| names-the-edited-row | An edited row is found, and `verify_chain` names it. | `GUARANTEES.md` | 2026-12-23 (`8027f35`) | 2026-12-27 (`11c69f2`, removed) | As in the row above. |
| repaired-by-the-next-append | After a crash between the row and the head file, "this one state is repaired by the next append". | `README.md` | 2026-12-16 (`fe392d4`) | 2026-12-27 (`a00b636`, fixed) | True after one such crash. After two in a row the ledger refused every later append (DEFECTS.md: two-crashes). It is true since the fix. |
| table-covered-on-linux | The test suite covers the same failures as the recovery table on Linux. | `README.md` | 2026-12-22 (`8e72478`) | 2026-12-27 (`11c69f2`, removed) | No test covered the last row, a temporary head file that was left behind. Now `tests/test_recovery.py` makes every state in the table, on Linux and Windows. |
| latest-release-supported | Supported: the latest release and `main`. | `SECURITY.md` | 2026-12-22 (`8e72478`) | 2026-12-27 (`11c69f2`, removed) | Fixes went to `main` only. Release 0.2.0 never got one. |
| hook-by-cp | Copy the pre-push hook with `cp`, and it refuses a bad push before anything is sent. | `README.md` | 2026-12-18 (`98430cb`) | 2026-12-23 (`8027f35`, fixed) | On Linux the copied file was not marked as executable. Git skipped it and pushed without a check. It is true since the fix. |
| version-of-unreleased-code | Version `0.2.0`, for code that had changed after the 0.2.0 tag. | `ledgerchain.py` | 2026-12-22 (`a1ba17f`) | 2026-12-23 (`6082c8a`, removed) | That code was never released as 0.2.0. It was called `0.3.0.dev0` until release 0.3.0. |
| sixty-tests | (60 tests) | `README.md` | 2026-12-23 (`db1d209`) | 2026-12-23 (`378fe68`, removed) | The suite had 70. The count is now written by `tools/facts.py`, and a test fails when it is out of date. |
| comparison-with-packages-we-never-ran | It named five other packages and said that several of them add signing, redaction, Merkle roots, async APIs and database backends. | `README.md` | 2026-12-04 (`4986d95`) | 2026-12-27 (`fa4ae3d`, removed) | We never installed, ran or read those packages. The sentence itself said "we did not test them". |
| thousands-not-millions | This suits ledgers of thousands of rows, not millions. | `README.md` | 2026-12-04 (`4986d95`) | 2026-12-27 (`fa4ae3d`, removed) | Speed was never timed, at any size. |
| coverage-90 | Measured 90% coverage on 2026-12-26. | `README.md` | 2026-12-26 (`6c39cae`) | 2026-12-27 (`fa4ae3d`, removed) | Right on the day, and out of date one day later, when CI measured 93%. The public log of CI run 51957076420 shows the 90%, for as long as GitHub keeps it. CI now fails if the README is more than 1 point away from the measurement. |
| lock-figures-without-output | The longest wait for one append fell from 4.9 s to 2.1 s with 8 writers and from 11.6 s to 3.2 s with 16, and `LOCK_TIMEOUT` refusals fell from 3 to 0. | `README.md` | 2026-12-26 (`5685e2e`) | 2026-12-27 (`fa4ae3d`, removed) | The runs were made, but their output was not kept, so nobody can count these figures again. The same holds for two rates of a false alarm in CHANGELOG.md (9 or 10 of 600 checks, about half of the checks with 4000 rows), which are marked there. |
| human-review-of-the-release | A human reviews the release before it is published. | `HOW-THIS-IS-MADE.md` | 2026-12-04 (`4986d95`) | 2026-12-27 (`ce6a45b`, removed) | Nothing in this repository records such a review, so a reader cannot check it. No pull request has a recorded review. The file now says what can be checked. |

The dates are those of the commits; `main` has each one from its merge on. Until: "removed" means that the words were taken out by that commit, "fixed" that the code was changed and the words became true.

Check it yourself: `python -m unittest discover -s tests -p test_corrections.py`. It looks in the git history: the words were in the file at the first commit and just before the commit that removed them, and are not in the file today. It cannot check the last column.

What this does not show: that the list is complete.
