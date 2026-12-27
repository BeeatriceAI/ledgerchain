# Corrections

This table lists statements that stood in this repository and were wrong, or that nobody could check. Each row says what we said, what is true, and from when until when it stood. Defects in the code are in [DEFECTS.md](DEFECTS.md), not here.

| Id | What was said | Where | From | Until | What is true |
|---|---|---|---|---|---|
| repaired-by-the-next-append | After a crash between the row and the head file, "this one state is repaired by the next append". | `README.md`, crash table | 2026-12-16 (`fe392d4`) | 2026-12-27 (`a00b636`, the fix) | True after one such crash. After two in a row the ledger refused every later append (DEFECTS.md: two-crashes). The sentence is still there, and is true since the fix. |
| hook-by-cp | Copy the pre-push hook with `cp`, and it refuses a bad push before anything is sent. | `README.md` | 2026-12-18 (`98430cb`) | 2026-12-23 (`8027f35`) | On Linux the copied file was not marked as executable. Git skipped it and pushed without a check. |
| version-of-unreleased-code | Version `0.2.0`, for code that had changed after the 0.2.0 tag. | `ledgerchain.py`, `pyproject.toml` | 2026-12-22 (tag `v0.2.0`) | 2026-12-23 (`6082c8a`) | That code was never released as 0.2.0. It is `0.3.0.dev0`. |
| sixty-tests | "(60 tests)" | `README.md` | 2026-12-23 (`db1d209`) | 2026-12-23 (`378fe68`) | The suite had 70. The count is now written by `tools/facts.py`, and a test fails when it is out of date. |
| comparison-with-packages-we-never-ran | It named five other packages and said that several of them add signing, redaction, Merkle roots, async APIs and database backends. | `README.md`, "Honest comparison" | 2026-12-04 (`4986d95`) | 2026-12-27 | We never installed, ran or read those packages. The sentence itself said "we did not test them". The section is removed. |
| thousands-not-millions | "this suits ledgers of thousands of rows, not millions" | `README.md`, "Measured results" | 2026-12-04 (`4986d95`) | 2026-12-27 | Speed was never timed, at any size. |
| figures-without-kept-output | Figures from runs on 2026-12-26: 90% coverage, no lost row in 40 kills, 400 of 400 rows with 8 writers, the longest wait for one append falling from 4.9 s to 2.1 s with 8 writers and from 11.6 s to 3.2 s with 16, and `LOCK_TIMEOUT` refusals falling from 3 to 0. | `README.md` | 2026-12-26 (`6c39cae`, `5685e2e`) | 2026-12-27 | The runs were made, but their output was not kept, so nobody can count these figures again. They are removed. A kept output is in `receipts/`, and every CI run prints a new one. The same holds for the rates of the false alarm in CHANGELOG.md (9 or 10 of 600 checks, about half of the checks with 4000 rows): no output was kept. |
| human-review-of-the-release | "A human reviews the release before it is published." | `HOW-THIS-IS-MADE.md` | 2026-12-04 (`4986d95`) | 2026-12-27 | Nothing in this repository records such a review, so a reader cannot check it. No pull request has a recorded review. The file now says what can be checked. |

Rows that end on 2026-12-27 without a commit ended with the pull request that added this file.

What this does not show: that the list is complete. No script checks these rows yet.
