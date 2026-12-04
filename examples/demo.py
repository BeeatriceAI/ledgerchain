"""Synthetic demo: write three rows, verify, tamper with one, verify again."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ledgerchain as lc

path = os.path.join(tempfile.mkdtemp(), "demo.jsonl")
for ev in ("job queued", "job started", "job finished"):
    lc.append_row(path, {"event": ev})
print(lc.verify_chain(path))
lines = open(path, encoding="utf-8").read().splitlines()
row = json.loads(lines[1]); row["event"] = "job skipped"; lines[1] = json.dumps(row, sort_keys=True)
open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print(lc.verify_chain(path))
