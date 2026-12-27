"""The facts line of the README, made from the files of this repository. Standard library only.

    python tools/facts.py            # print the line
    python tools/facts.py --write    # put it into README.md, between the two facts markers
    python tools/facts.py --check    # exit 1 if README.md does not carry exactly this line
    python tools/facts.py --check --coverage 93    # as the coverage job in CI does, with what it just measured

tests/test_facts.py runs the check, so CI fails when a fact changes and the README does not.
Every fact is read from a file. Coverage is measured only in CI: this script carries the number that the README
states, and the check fails if the measurement is more than 1 point away from it (it depends a little on timing)."""
import argparse, json, os, re, sys, unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
START, END = "<!-- facts: written by tools/facts.py, do not edit by hand -->", "<!-- /facts -->"
SYSTEMS = (("ubuntu", "Linux"), ("windows", "Windows"), ("macos", "macOS"))


def text(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def tests():
    """How many tests `python -m unittest discover -s tests` finds. They are loaded, not run."""
    loader = unittest.TestLoader()
    suite = loader.discover(os.path.join(ROOT, "tests"))
    if loader.errors:
        raise ValueError("a test file cannot be loaded: %s" % loader.errors[0])
    return suite.countTestCases()


def coverage_floor():
    """The percentage under which the coverage job in CI fails."""
    floors = set(re.findall(r"--fail-under=(\d+)", text(".github", "workflows", "tests.yml")))
    if len(floors) != 1:
        raise ValueError("tests.yml must name one coverage floor, found %s" % sorted(floors))
    return int(floors.pop())


def stated_coverage(readme):
    found = re.search(r"CI measures (\d+)% line and branch coverage", in_readme(readme) or "")
    return int(found.group(1)) if found else None


def platforms():
    """Where CI runs the tests, from the matrix in tests.yml: [("Linux", ["3.9", ...]), ...]"""
    found = {}
    for system, python in re.findall(r"\{os: ([\w.-]+), python: \"([\d.]+)\"\}", text(".github", "workflows", "tests.yml")):
        names = [name for key, name in SYSTEMS if system.startswith(key)]
        if not names:
            raise ValueError("unknown system in tests.yml: %s" % system)
        found.setdefault(names[0], []).append(python)
    if not found:
        raise ValueError("tests.yml names no system to test on")
    return [(name, sorted(found[name], key=lambda v: [int(x) for x in v.split(".")])) for _, name in SYSTEMS if name in found]


def releases():
    """(version of this copy, is it released, last released version, its date), from CHANGELOG.md and ledgerchain.py."""
    heads = re.findall(r"^## (.+)$", text("CHANGELOG.md"), re.M)
    done = [re.match(r"(\d+\.\d+\.\d+) - (\d{4}-\d\d-\d\d)(.*)$", h) for h in heads]
    done = [m for m in done if m and "never tagged" not in m.group(3)]
    if not done:
        raise ValueError("CHANGELOG.md names no tagged release")
    here = re.search(r'^__version__ = "([^"]+)"$', text("ledgerchain.py"), re.M).group(1)
    return here, here == done[0].group(1), done[0].group(1), done[0].group(2)


def line(coverage):
    defects = json.loads(text("tests", "defects.json"))
    here, released, last, day = releases()
    where = " and ".join("%s (Python %s)" % (name, ", ".join(v)) for name, v in platforms())
    parts = ["%d tests" % tests(),
             "CI measures %d%% line and branch coverage of `ledgerchain.py` and fails under %d%%" % (coverage, coverage_floor()),
             "CI runs the tests on %s" % where,
             "last release %s on %s" % (last, day),
             "`main` is %s, %s" % (here, "released" if released else "not released"),
             "%d defects listed, %d of them fixed only on `main`, after that release" % (
                 len(defects), sum(not r["release"] for r in defects)),
             "%d guarantees; a test holds each defect and each guarantee" % len(json.loads(text("tests", "guarantees.json")))]
    return "**Facts**, written by `python tools/facts.py` and checked by the tests: " + "; ".join(parts) + "."


def in_readme(readme):
    """The line between the markers, or None."""
    m = re.search(re.escape(START) + r"\n(.*)\n" + re.escape(END), readme)
    return m.group(1) if m else None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Print, write or check the facts line of the README.")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--coverage", type=int, help="the percentage that was just measured")
    ns = ap.parse_args(argv)
    readme = text("README.md")
    have, stated = in_readme(readme), stated_coverage(readme)
    if ns.write and ns.coverage is not None:
        stated = ns.coverage
    if stated is None:
        print("README.md states no coverage. Run: python tools/facts.py --write --coverage N")
        return 1
    if ns.coverage is not None and abs(ns.coverage - stated) > 1:
        print("README.md states %d%% coverage, measured: %d%%. Run: python tools/facts.py --write --coverage %d" % (stated, ns.coverage, ns.coverage))
        return 1
    want = line(stated)
    if ns.write:
        if have is None:
            print("README.md has no facts markers")
            return 1
        with open(os.path.join(ROOT, "README.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(readme.replace(START + "\n" + have + "\n" + END, START + "\n" + want + "\n" + END))
    elif ns.check and have != want:
        print("README.md does not carry the current facts. Run: python tools/facts.py --write\nREADME: %s\nfacts:  %s" % (have, want))
        return 1
    print(want)
    return 0


if __name__ == "__main__":
    sys.exit(main())
