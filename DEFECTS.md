# Defects found and fixed

Real defects of this repository, each with the commit that fixed it and the test that watches for it. The first commit is from 2026-12-04. All of these were found in our own reviews and testing; none came from a user report. "None yet" under "In release" means that the fix is only on `main`: the last release, 0.2.0, does not have it. Rows marked "review" are gaps that a second review found in an earlier fix before that fix was merged; the gap itself can be older than that fix.

| Id | Fixed on | In release | What went wrong | Fix commit | Regression test |
|---|---|---|---|---|---|
| nested-int-keys | 2026-12-22 | 0.2.0 | A row with nested integer keys whose order changes as text (9 and 10) was stored with a hash that never verified again, so the ledger refused every later row. | `8e72478` | `test_regressions.T.test_nested_integer_keys_do_not_break_the_chain` |
| stale-lock-race | 2026-12-22 | 0.2.0 | Two processes found the same stale lock; the second removed the lock the first had just taken, so both could write. | `8e72478` | `test_regressions.T.test_second_contender_cannot_steal_a_lock_that_was_just_taken_over` |
| lost-last-newline | 2026-12-22 | 0.2.0 | A ledger that had lost its last newline passed `verify`; the next append joined two rows on one line. | `8e72478` | `test_regressions.T.test_missing_last_newline_is_caught_before_the_next_append` |
| missing-ledger-cli | 2026-12-22 | 0.2.0 | `verify` on the command line said OK for a path that does not exist. | `8e72478` | `test_regressions.T.test_cli_verify_of_a_missing_ledger_is_not_ok` |
| same-values-rewrite | 2026-12-22 | 0.2.0 | A line rewritten so that JSON still gives the same values (a repeated key, other spacing) passed `verify`. | `b2ac53a` | `test_regressions.T.test_line_edited_into_a_different_text_with_the_same_values_is_caught` |
| missing-ledger-api | 2026-12-22 | none yet | `verify_chain` in Python still said OK for a missing ledger; the fix above covered only the command line. | `a1ba17f` | `test_regressions.Cycle2.test_verify_chain_of_a_missing_ledger_is_not_ok` |
| temp-name-collision | 2026-12-22 | none yet | Two writes of one JSON file in the same millisecond used the same temporary file, and one failed. | `a1ba17f` | `test_regressions.Cycle2.test_two_writes_in_the_same_millisecond_use_different_temp_files` |
| retry-stores-twice | 2026-12-22 | none yet | `append_row` could raise `WRITE_BLOCKED` after the row was written, so a caller that tried again stored it twice. | `ada34c7` | `test_regressions.FollowUp.test_write_blocked_means_nothing_was_written` |
| silent-truncate | 2026-12-22 | none yet | The fix for retry-stores-twice trusted a truncate that did nothing, and still said that nothing was written. (review) | `c117d71` | `test_regressions.TakeBack.test_a_truncate_that_does_nothing_is_not_reported_as_nothing_written` |
| cuts-another-row | 2026-12-22 | none yet | The same fix could cut off a row that another writer had added. (review) | `c117d71` | `test_regressions.TakeBack.test_another_writers_shorter_row_is_never_cut` |
| take-back-without-lock | 2026-12-22 | none yet | The same fix shortened the ledger even when the writer no longer held the lock. (review) | `c117d71` | `test_regressions.TakeBack.test_a_writer_that_lost_its_lock_does_not_truncate` |
| guard-skips-pull-requests | 2026-12-22 | none yet | The commit e-mail check in CI passed a pull request without looking at its commits: there is no local branch there, and only branches and tags were checked. | `d8c83af` | `test_commit_email_check.Guard.test_a_commit_that_is_on_no_local_branch_is_checked` |
| hook-skips-without-python | 2026-12-23 | none yet | The pre-push hook let a push through without any check when it found no Python. | `8027f35` | `test_commit_email_check.RealPush.test_the_hook_stops_the_push_if_it_finds_no_python` |
| hook-takes-a-placeholder | 2026-12-23 | none yet | If `python3` was only a placeholder that prints a hint, as Windows can have, the hook used it and refused every push, although `python` worked. | `08e0e07` | `test_commit_email_check.RealPush.test_a_python3_that_only_prints_a_hint_is_passed_over` |
| hook-trusts-exit-code-0 | 2026-12-23 | none yet | The fix for hook-takes-a-placeholder took any program that ended with exit code 0 for Python, so a placeholder like that let the push through unchecked. (review) | `eafd696` | `test_commit_email_check.RealPush.test_a_hint_that_reports_success_is_not_taken_for_python` |
| hook-bad-object | 2026-12-23 | none yet | If somebody else had pushed first, the hook stopped with `bad object` instead of git's own advice to fetch. | `08e0e07` | `test_commit_email_check.RealPush.test_if_somebody_else_pushed_first_git_says_so` |
| hook-skips-the-tagger | 2026-12-23 | none yet | The hook let an annotated tag through whose tagger address is not a noreply address; only the check in CI looked at taggers. | `08e0e07` | `test_commit_email_check.RealPush.test_the_hook_checks_the_tagger_of_a_pushed_tag` |
| false-tamper-alarm | 2026-12-27 | none yet | `verify` could call a healthy ledger broken (`tail dropped`) while a program was appending to it. | `ab07875` | `test_regressions.VerifyBesideAWriter.test_rows_added_while_verify_reads_are_not_reported_as_damage` |
| two-crashes | 2026-12-27 | none yet | Two crashes in a row between the row and the head file locked the ledger for good. | `a00b636` | `test_regressions.CrashesInARow.test_two_crashes_before_the_head_do_not_lock_the_ledger` |
| writes-without-its-lock | 2026-12-27 | none yet | A writer that stood still until another one took its lock over still wrote its row, which broke the chain. | `72f6dfc` | `test_regressions.LockFaults.test_a_writer_that_lost_its_lock_adds_nothing` |
| lock-stays-after-release | 2026-12-27 | none yet | On Windows, a program that had the lock file open at the moment of release made it stay, and other writers were refused until it was 120 s old. | `72f6dfc` | `test_regressions.LockFaults.test_a_lock_file_that_is_blocked_for_a_moment_is_still_removed` |
| takeover-stays | 2026-12-27 | none yet | The same for the `.takeover` file, which blocked every later takeover until somebody deleted it. | `72f6dfc` | `test_regressions.LockFaults.test_a_takeover_file_that_is_blocked_for_a_moment_is_still_removed` |
| wait-follows-the-clock | 2026-12-27 | none yet | If the clock was set back while a writer waited for the lock, it waited that much longer than its limit. | `72f6dfc` | `test_regressions.LockFaults.test_the_time_limit_holds_when_the_clock_is_set_back` |
| stores-what-it-cannot-read | 2026-12-27 | none yet | On Python 3.11, `append_row` stored a row nested 938 or more levels deep that a later `verify` could not read, so the ledger was refused for good. | `237b0f6` | `test_regressions.DeepRows.test_a_row_nested_deeper_than_100_levels_is_refused_and_nothing_is_written` |
| one-value-lost | 2026-12-27 | none yet | A Python dict with two keys that are one key in JSON (`1` and `"1"`) was stored with the second value only, and `append_row` reported success. | `3b77d76` | `test_regressions.KeyClash.test_two_keys_that_become_one_in_json_are_refused` |

One more defect is not in the table, because it is a file mode and not a text: `tools/hooks/pre-push` was not marked as executable, so on Linux git ignored the hook after the `cp` in the README and pushed without a check (macOS not tried). Found on 2026-12-22 by the first test that makes a real `git push`; the three tests `test_the_hook_...` in `tests/test_commit_email_check.py` fail on Linux without the mode.

Check it yourself:

```
python tools/revert_check.py             # undo each fix in a temporary copy
python tools/revert_check.py --history   # use the file from git before and at each fix commit
python tools/revert_check.py --release   # use the file of release 0.2.0: which fixes it has, and which it does not
```

For every row the named test has to fail without the fix, with the expected message, and pass with it. The test suite runs the first command; CI also runs the other two. The undone passages are in `tests/defects.json`; they bring the old behaviour back, but are not always the old code word for word. The other two commands use the real old files.

The seven rows from `false-tamper-alarm` to `stores-what-it-cannot-read` come from an audit on 2026-12-27, and `one-value-lost` from a review on the same day. What these fixes do not cover:

- `false-tamper-alarm`: a program that opens the ledger or its head file so that nobody else can read them can still make `verify` say BROKEN. Next to the listed test, `test_verify_beside_a_real_writer_never_says_broken` runs a real writer and `verify` at the same time.
- `two-crashes`: a crash during the very first append still needs a person, and so does a ledger that an older copy left with two rows beyond its head.
- `writes-without-its-lock`: the instant between the last check and the write stays open. No lock made of a file can close it.
- `lock-stays-after-release`, `takeover-stays`: a program that keeps the file open for more than 2 seconds.
- `wait-follows-the-clock`: whether a lock is stale is still decided by the clock.
- `stores-what-it-cannot-read`: a ledger that already holds such a row stays refused. The fault was seen on Python 3.11.9 on Windows; 3.13 and 3.14 did not show it, and 3.9, 3.10 and 3.12 were not tried before the fix. Rows of 101 to about 900 levels, which older copies stored and could read, still verify; a new one is refused.

- `one-value-lost`: a row that an older copy stored without the lost value cannot be told from a complete one.

What this does not show: that the list is complete, that a defect cannot come back in a form the test does not cover, or that there are no others.
