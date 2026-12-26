#! /cvmfs/sphenix.sdcc.bnl.gov/alma9.2-gcc-14.2.0/opt/sphenix/core/bin/python3

import json
from collections import defaultdict

with open("raw/elink_all.json") as f:
    data = json.load(f)

# key = (hostname, fee_id, timestamp)
samples = defaultdict(dict)

for r in data["data"]["result"]:
    m = r["metric"]
    host = m["hostname"]
    fee = m["fee_id"]
    status = m["status"]

    for t, v in r["values"]:
        samples[(host, fee, t)][status] = float(v)

n_complete = 0
n_sum_bad = 0
n_latched_bad = 0

print("Exceptions:")

for key, s in sorted(samples.items()):
    if all(x in s for x in ("enabled", "Invalid", "Latched")):
        n_complete += 1

        if s["enabled"] + s["Invalid"] != 32:
            n_sum_bad += 1
            print("SUM:", key, s)

        if s["Latched"] != s["enabled"]:
            n_latched_bad += 1
            print("LATCH:", key, s)

print()
print("Complete samples:", n_complete)
print("enabled + Invalid != 32:", n_sum_bad)
print("Latched != enabled:", n_latched_bad)
