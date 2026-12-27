"""The facts line of the README, made from the files of this repository. Standard library only.

    python tools/facts.py            # print the line
    python tools/facts.py --write    # put it into README.md, between the two facts markers
    python tools/facts.py --check    # exit 1 if README.md does not carry exactly this line

tests/test_facts.py runs the check, so CI fails when a fact changes and the README does not.
Every fact is read from a file: nothing here is typed by hand, and nothing is measured at run time."""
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


def line():
    here, released, last, day = releases()
    where = " and ".join("%s (Python %s)" % (name, ", ".join(v)) for name, v in platforms())
    parts = ["%d tests" % tests(),
             "CI fails under %d%% line and branch coverage of `ledgerchain.py`" % coverage_floor(),
             "CI runs the tests on %s" % where,
             "last release %s on %s" % (last, day),
             "`main` is %s, %s" % (here, "released" if released else "not released"),
             "%d defects and %d guarantees listed, each held by a test" % (
                 len(json.loads(text("tests", "defects.json"))), len(json.loads(text("tests", "guarantees.json"))))]
    return "**Facts**, written by `python tools/facts.py` and checked by the tests: " + "; ".join(parts) + "."


def in_readme(readme):
    """The line between the markers, or None."""
    m = re.search(re.escape(START) + r"\n(.*)\n" + re.escape(END), readme)
    return m.group(1) if m else None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Print, write or check the facts line of the README.")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ns = ap.parse_args(argv)
    want, readme = line(), text("README.md")
    have = in_readme(readme)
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
