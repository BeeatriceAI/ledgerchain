# Defects found and fixed

Real defects of this repository, each with the commit that fixed it and the test that watches for it. The first commit is from 2026-12-04. All of these were found in our own reviews and testing and fixed on 2026-12-22 or 23; none came from a user report. Rows marked "review" are gaps that a second review found in an earlier fix before that fix was merged; the gap itself can be older than that fix.

| Id | What went wrong | Fix commit | Regression test |
|---|---|---|---|
| nested-int-keys | A row with nested integer keys whose order changes as text (9 and 10) was stored with a hash that never verified again, so the ledger refused every later row. | `8e72478` | `test_regressions.T.test_nested_integer_keys_do_not_break_the_chain` |
| stale-lock-race | Two processes found the same stale lock; the second removed the lock the first had just taken, so both could write. | `8e72478` | `test_regressions.T.test_second_contender_cannot_steal_a_lock_that_was_just_taken_over` |
| lost-last-newline | A ledger that had lost its last newline passed `verify`; the next append joined two rows on one line. | `8e72478` | `test_regressions.T.test_missing_last_newline_is_caught_before_the_next_append` |
| missing-ledger-cli | `verify` on the command line said OK for a path that does not exist. | `8e72478` | `test_regressions.T.test_cli_verify_of_a_missing_ledger_is_not_ok` |
| same-values-rewrite | A line rewritten so that JSON still gives the same values (a repeated key, other spacing) passed `verify`. | `b2ac53a` | `test_regressions.T.test_line_edited_into_a_different_text_with_the_same_values_is_caught` |
| missing-ledger-api | `verify_chain` in Python still said OK for a missing ledger; the fix above covered only the command line. | `a1ba17f` | `test_regressions.Cycle2.test_verify_chain_of_a_missing_ledger_is_not_ok` |
| temp-name-collision | Two writes of one JSON file in the same millisecond used the same temporary file, and one failed. | `a1ba17f` | `test_regressions.Cycle2.test_two_writes_in_the_same_millisecond_use_different_temp_files` |
| retry-stores-twice | `append_row` could raise `WRITE_BLOCKED` after the row was written, so a caller that tried again stored it twice. | `ada34c7` | `test_regressions.FollowUp.test_write_blocked_means_nothing_was_written` |
| silent-truncate | The fix for retry-stores-twice trusted a truncate that did nothing, and still said that nothing was written. (review) | `c117d71` | `test_regressions.TakeBack.test_a_truncate_that_does_nothing_is_not_reported_as_nothing_written` |
| cuts-another-row | The same fix could cut off a row that another writer had added. (review) | `c117d71` | `test_regressions.TakeBack.test_another_writers_shorter_row_is_never_cut` |
| take-back-without-lock | The same fix shortened the ledger even when the writer no longer held the lock. (review) | `c117d71` | `test_regressions.TakeBack.test_a_writer_that_lost_its_lock_does_not_truncate` |
| guard-skips-pull-requests | The commit e-mail check in CI passed a pull request without looking at its commits: there is no local branch there, and only branches and tags were checked. | `d8c83af` | `test_commit_email_check.Guard.test_a_commit_that_is_on_no_local_branch_is_checked` |
| hook-skips-without-python | The pre-push hook let a push through without any check when it found no Python. | `8027f35` | `test_commit_email_check.RealPush.test_the_hook_stops_the_push_if_it_finds_no_python` |
| hook-takes-a-placeholder | If `python3` was only a placeholder that prints a hint, as Windows can have, the hook used it and refused every push, although `python` worked. | `08e0e07` | `test_commit_email_check.RealPush.test_a_python3_that_only_prints_a_hint_is_passed_over` |
| hook-trusts-exit-code-0 | The fix for hook-takes-a-placeholder took any program that ended with exit code 0 for Python, so a placeholder like that let the push through unchecked. (review) | `eafd696` | `test_commit_email_check.RealPush.test_a_hint_that_reports_success_is_not_taken_for_python` |
| hook-bad-object | If somebody else had pushed first, the hook stopped with `bad object` instead of git's own advice to fetch. | `08e0e07` | `test_commit_email_check.RealPush.test_if_somebody_else_pushed_first_git_says_so` |
| hook-skips-the-tagger | The hook let an annotated tag through whose tagger address is not a noreply address; only the check in CI looked at taggers. | `08e0e07` | `test_commit_email_check.RealPush.test_the_hook_checks_the_tagger_of_a_pushed_tag` |

One more defect is not in the table, because it is a file mode and not a text: `tools/hooks/pre-push` was not marked as executable, so on Linux git ignored the hook after the `cp` in the README and pushed without a check (macOS not tried). Found on 2026-12-22 by the first test that makes a real `git push`; the three tests `test_the_hook_...` in `tests/test_commit_email_check.py` fail on Linux without the mode.

Check it yourself:

```
python tools/revert_check.py             # undo each fix in a temporary copy
python tools/revert_check.py --history   # use the file from git before and at each fix commit
```

For every row the named test has to fail without the fix, with the expected message, and pass with it. The test suite runs the first command; CI also runs the second. The undone passages are in `tests/defects.json`; they bring the old behaviour back, but are not always the old code word for word. The second command uses the real old file.

What this does not show: that the list is complete, that a defect cannot come back in a form the test does not cover, or that there are no others.
