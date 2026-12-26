#!/usr/bin/env python3

import csv
import glob
import math
from collections import Counter


FILES = "processed/run_*/electronics_history.csv"

transitions = Counter()
paths_to_zero = Counter()

n_files = 0
n_fee_histories = 0
n_zero_arrivals = 0


def read_value(s):
    if s == "" or s.lower() == "nan":
        return None
    return int(float(s))


for filename in sorted(glob.glob(FILES)):

    n_files += 1

    #
    # The compact file is not necessarily grouped by FEE,
    # so collect each FEE's states first.
    #
    histories = {}

    with open(filename, newline="") as f:

        reader = csv.DictReader(f)

        for row in reader:

            key = (row["hostname"], int(row["fee_id"]))

            histories.setdefault(key, []).append(
                (
                    int(row["begin_time"]),
                    read_value(row["rx_ready"]),
                    read_value(row["elink_enabled"]),
                )
            )

    for key, history in histories.items():

        n_fee_histories += 1
        history.sort()

        #
        # Keep the observed e-link states in chronological order.
        # NaN remains a boundary: we do NOT connect states across
        # a period where the FEE/e-link measurement disappeared.
        #
        path = []

        for timestamp, rx, elink in history:

            if elink is None:

                #
                # Measurement disappeared.
                # Any developing finite-state path ends here.
                #
                path = []
                continue

            if not path:
                path = [elink]
                continue

            old = path[-1]

            #
            # The compact history should already eliminate identical
            # joint states, but RX can change without elink changing.
            #
            if elink == old:
                continue

            transitions[(old, elink)] += 1
            path.append(elink)

            #
            # Every arrival at zero closes one falloff path.
            #
            if elink == 0:

                paths_to_zero[tuple(path)] += 1
                n_zero_arrivals += 1

                #
                # Start fresh from zero.  If it later recovers,
                # subsequent transitions remain observable.
                #
                path = [0]


print()
print("========================================")
print("E-LINK FALLOFF ANALYSIS")
print("========================================")
print(f"Files scanned       : {n_files}")
print(f"FEE/run histories   : {n_fee_histories}")
print(f"Arrivals at zero    : {n_zero_arrivals}")

print()
print("MOST COMMON E-LINK TRANSITIONS")
print("----------------------------------------")

for (old, new), count in transitions.most_common(50):
    print(f"{old:3d} -> {new:3d} : {count:10d}")

print()
print("MOST COMMON PATHS ENDING AT ZERO")
print("----------------------------------------")

for path, count in paths_to_zero.most_common(100):

    text = " -> ".join(str(x) for x in path)

    print(f"{count:10d} : {text}")

print()
print("========================================")
