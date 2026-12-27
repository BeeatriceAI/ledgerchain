# What the code promises, and the test for each promise

These hold on one machine with a local disk. The limits are in the README. The chain does not say who wrote a row: one row added at the end by hand, with a right hash, is accepted. It is not a signature: someone who rewrites the ledger and its head file together is found only if you kept a head elsewhere.

Check it yourself: `python -m unittest discover -s tests -p test_guarantees.py`. For every row it takes the guarantee out of the code in a temporary copy and requires the named test to fail, with the expected message; with the unchanged code the test has to pass. The passages it changes are in `tests/guarantees.json`.

| Id | Guarantee | Test |
|---|---|---|
| edited-row | An edited row is found, and `verify_chain` names the first place where the chain stops fitting. | `test_ledgerchain.T.test_edited_row` |
| rewritten-line | A line rewritten so that JSON still gives the same values is found. | `test_regressions.T.test_line_edited_into_a_different_text_with_the_same_values_is_caught` |
| dropped-tail | Rows cut off at the end are found. | `test_ledgerchain.T.test_dropped_tail_caught_by_head` |
| missing-head | A ledger without its head file does not verify. | `test_ledgerchain.T.test_missing_head_file` |
| rows-behind-the-back | Two or more rows written without `append_row` are found, also if their hashes are right. | `test_ledgerchain.T.test_rows_beyond_the_head` |
| torn-line | A half-written last line is an error and is never skipped. | `test_ledgerchain.T.test_torn_line` |
| verify-beside-a-writer | `verify_chain` may run while `append_row` writes: rows added meanwhile are not reported as damage. | `test_regressions.VerifyBesideAWriter.test_rows_added_while_verify_reads_are_not_reported_as_damage` |
| no-append-on-a-broken-chain | `append_row` refuses to add to a ledger that does not verify. | `test_ledgerchain.T.test_append_refuses_broken_chain` |
| crash-before-the-head | After a crash between the row and the head file, the ledger verifies and the next append repairs the head. | `test_ledgerchain.T.test_one_row_ahead_of_the_head_is_repaired_by_the_next_append` |
| crash-again-and-again | The same holds if writers die at that point several times in a row, from the second row on. | `test_regressions.CrashesInARow.test_two_crashes_before_the_head_do_not_lock_the_ledger` |
| one-writer | While one writer holds the lock, another waits and then gives up; it does not write. | `test_ledgerchain.T.test_live_lock_times_out` |
| lost-lock | A writer whose lock was taken over adds nothing (`LOCK_LOST`), if it notices this before it starts to write the row. | `test_regressions.LockFaults.test_a_writer_that_lost_its_lock_adds_nothing` |
| lock-released | If another program blocks the lock file for a moment (Windows), it is still removed when the writer is done. | `test_regressions.LockFaults.test_a_lock_file_that_is_blocked_for_a_moment_is_still_removed` |
| one-takeover | Of two writers that find the same stale lock, only one takes it over. | `test_regressions.T.test_second_contender_cannot_steal_a_lock_that_was_just_taken_over` |
| blocked-append | `WRITE_BLOCKED` means that nothing was added, so a retry stores the row once. | `test_regressions.FollowUp.test_write_blocked_means_nothing_was_written` |
| reserved-keys | A row that uses `seq`, `prev_sha` or `row_sha` is refused, not overwritten. | `test_regressions.T.test_reserved_keys_are_refused_not_overwritten` |
| whole-file-or-old-file | If `write_json_atomic` stops in the middle, the old file is still there, whole. | `test_ledgerchain.T.test_a_write_that_stops_in_the_middle_leaves_the_old_file` |
| kept-head | A ledger and head file rewritten together do verify, but not against a head you kept (`verify --expect`). | `test_regressions.Cycle2.test_cli_head_prints_the_anchor_and_expect_checks_it` |
| stable-hash | The row hash does not change between versions, so old ledgers still verify. | `test_regressions.T.test_hash_format_is_stable` |
| no-row-too-deep | A row nested more than 100 levels deep is refused before anything is written, so that no row is stored that a later reader cannot get back. | `test_regressions.DeepRows.test_a_row_nested_deeper_than_100_levels_is_refused_and_nothing_is_written` |

Not in the table, because no test of ours shows it: behaviour on network drives, on a full disk or after a power loss. Nor is it covered that a writer loses its lock in the instant between the last check and the write, or that a program blocks a file for more than 2 seconds. The test for `one-writer` holds the lock itself; that several threads and processes writing at once lose no row is tested too (`test_separate_processes_append_without_loss`), but such a test depends on timing.
