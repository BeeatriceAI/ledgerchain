# How this is made

**Who writes it.** The design comes from a private tool that the owner of the studio directed and used. The public code, the tests and the documents were written by AI coding agents. Those agents were Anthropic Claude models, and they worked from the owner's instructions. Most commit messages name the model in a `Co-Authored-By` line.

**How it is reviewed.** Since 2026-12-18, every change goes through a pull request, and no pull request has a review recorded on GitHub. The same account opens and merges each of those pull requests. The tests run on Linux and Windows for every pull request. For every listed defect and every listed guarantee, a script takes the fix or the guarantee out of a copy of the code. That script then requires the named test to fail in that copy. A second AI session that did not write the change has read some changes before the merge, not all of them. Separate AI audits attacked the merged code, and DEFECTS.md says which rows they found.

**What nobody has done.** As far as we know, no person outside the studio has reviewed or audited this code, and we do not claim a human code review of every line. That AI wrote the code is stated because it is true, and it is not a claim about quality. Read the code and run the tests yourself.

Check it yourself:

```
git log --format="%h %an %s%n%b"                              # who and which model, commit by commit
gh pr list --repo BeeatriceAI/ledgerchain --state all          # every pull request
gh api repos/BeeatriceAI/ledgerchain/pulls/14/reviews          # the reviews of one pull request: an empty list
python tools/revert_check.py                                   # each defect: the test fails without the fix
python -m unittest discover -s tests -p test_guarantees.py    # each guarantee: the test fails without it
```
