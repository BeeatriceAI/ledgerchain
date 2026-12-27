"""Synthetic demo: write three rows, verify, change one word by hand, verify again."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ledgerchain as lc


def said(result):
    ok, row, why = result
    return "OK " + why if ok else "BROKEN row %d: %s" % (row, why)


with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "demo.jsonl")
    for event in ("job queued", "approval granted", "job finished"):
        lc.append_row(path, {"event": event})
    print("wrote 3 rows to a new ledger")
    print("verify:", said(lc.verify_chain(path)))
    with open(path, encoding="utf-8") as f:
        text = f.read()
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("granted", "refused"))
    print("changed one word in row 2 of the file: granted -> refused")
    print("verify:", said(lc.verify_chain(path)))
