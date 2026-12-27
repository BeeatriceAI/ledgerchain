# Contributing

```
git clone https://github.com/BeeatriceAI/ledgerchain
cd ledgerchain
python -I -B -m unittest discover -s tests
```

The suite takes a minute or two. Every CI run shows how long it took there.

- Python 3.9 or newer. No runtime dependencies: standard library only.
- A bug fix comes with a test that fails without the fix, and a row in `tests/defects.json` and DEFECTS.md. `"release": null` there means that no release has the fix yet.
- The `console` blocks in the README are run by `tests/test_readme.py`. If you change an output, change the README too.
- The messages in WHEN-SOMETHING-WENT-WRONG.md are compared with the real ones by `tests/test_recovery.py`. A new row needs a method of the same name there.
- Commit with a GitHub noreply address; CI checks it (`tools/commit_email_check.py`). More under "Commit e-mail guard" below.
- The facts line at the top of the README is written by `python tools/facts.py --write`. Do not type a test count, a platform or a version into the README by hand; `tests/test_facts.py` fails when the line is out of date.
- A number in the README needs a command that makes it again and a kept output beside it, as in `receipts/`.
- No real tokens, names, hostnames or private paths in code, tests or issues.
- Contributions are licensed under Apache-2.0.

## Commit e-mail guard

`tools/commit_email_check.py` (standard library only) fails CI if a commit author, committer or tagger email is not a GitHub noreply address; the few exceptions are listed in `.commit-email-allow`. Local guard, which refuses the push before anything is sent: `cp tools/hooks/pre-push .git/hooks/pre-push`. It needs Python; without it the push is refused too. It looks at e-mail addresses only, not at the content of files. A merge of a signed tag copies the tag, tagger address included, into the merge commit (`mergetag`); neither the hook nor the check in CI reads that copy. The hook does not look at what a push replaces: with `--force`, a push over commits that somebody else pushed first goes through. `tests/test_commit_email_check.py` makes real pushes through the hook to a temporary folder (run on Linux and Windows, not on macOS).
