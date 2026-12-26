#!/usr/bin/env python3

import csv
import glob
import re
from collections import Counter, defaultdict


FILES = "processed/run_*/electronics_history.csv"
OUTPUT = "elink_intermediate_transitions.csv"


def read_value(s):
    if s == "" or s.lower() == "nan":
        return None
    return int(float(s))


def get_run_number(filename):
    m = re.search(r"run_(\d+)", filename)
    if not m:
        raise RuntimeError(f"Cannot determine run number from {filename}")
    return int(m.group(1))


def state_string(x):
    state = x["elink"]
    value = "NaN" if state is None else str(state)

    return (
        f"{value}"
        f"[{x['begin']}:{x['end']};n={x['n_samples']}]"
    )


#
# Global summaries by physical FEE.
#
fee_summary = defaultdict(lambda: {
    "runs": set(),
    "transitions": Counter(),
    "n_transitions": 0,
})

output_rows = []

n_files = 0
n_fee_runs = 0


for filename in sorted(glob.glob(FILES)):

    n_files += 1
    run = get_run_number(filename)

    histories = defaultdict(list)

    with open(filename, newline="") as f:

        reader = csv.DictReader(f)

        for row in reader:

            key = (row["hostname"], int(row["fee_id"]))

            histories[key].append({
                "begin": int(row["begin_time"]),
                "end": int(row["end_time"]),
                "rx": read_value(row["rx_ready"]),
                "elink": read_value(row["elink_enabled"]),
                "n_samples": int(row["n_samples"]),
            })

    for (hostname, fee_id), history in histories.items():

        n_fee_runs += 1
        history.sort(key=lambda x: x["begin"])

        #
        # Preserve the complete observed trajectory for this FEE/run.
        #
        trajectory = " -> ".join(
            state_string(x) for x in history
        )

        #
        # Look only at adjacent compact states.
        #
        # NaN therefore automatically prevents us from inventing
        # a transition across an observational gap.
        #
        for i in range(1, len(history)):

            old = history[i - 1]
            new = history[i]

            a = old["elink"]
            b = new["elink"]

            if a is None or b is None:
                continue

            #
            # The diagnostic of interest:
            #
            #       intermediate N1 -> intermediate N2
            #
            # where N1 != N2.
            #
            if (
                0 < a < 32 and
                0 < b < 32 and
                a != b
            ):

                summary = fee_summary[(hostname, fee_id)]

                summary["runs"].add(run)
                summary["transitions"][(a, b)] += 1
                summary["n_transitions"] += 1

                output_rows.append({
                    "run": run,
                    "hostname": hostname,
                    "fee_id": fee_id,

                    "old_state": a,
                    "new_state": b,

                    "old_begin_time": old["begin"],
                    "old_end_time": old["end"],
                    "old_samples": old["n_samples"],

                    "new_begin_time": new["begin"],
                    "new_end_time": new["end"],
                    "new_samples": new["n_samples"],

                    "trajectory": trajectory,
                })


#
# Write every actual intermediate -> intermediate transition.
#
fields = [
    "run",
    "hostname",
    "fee_id",

    "old_state",
    "new_state",

    "old_begin_time",
    "old_end_time",
    "old_samples",

    "new_begin_time",
    "new_end_time",
    "new_samples",

    "trajectory",
]


with open(OUTPUT, "w", newline="") as f:

    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(output_rows)


#
# Rank FEEs by number of genuine within-run intermediate transitions.
#
ranked = sorted(
    fee_summary.items(),
    key=lambda item: item[1]["n_transitions"],
    reverse=True
)


print()
print("==========================================================================")
print("TPC E-LINK INTERMEDIATE -> INTERMEDIATE TRANSITIONS")
print("==========================================================================")
print(f"Run files scanned                  : {n_files}")
print(f"FEE/run histories                  : {n_fee_runs}")
print(f"Intermediate transitions           : {len(output_rows)}")
print(f"Physical FEEs producing transitions: {len(ranked)}")
print()


print("TRANSITIONS BY PHYSICAL FEE")
print("--------------------------------------------------------------------------")
print(
    "FEE               runs   transitions   distinct   transition breakdown"
)
print("--------------------------------------------------------------------------")

for (hostname, fee_id), info in ranked:

    breakdown = " ".join(
        f"{a}->{b}:{count}"
        for (a, b), count in
        sorted(
            info["transitions"].items(),
            key=lambda item: (-item[1], item[0])
        )
    )

    print(
        f"{hostname:8s} fee{fee_id:02d} "
        f"{len(info['runs']):6d} "
        f"{info['n_transitions']:13d} "
        f"{len(info['transitions']):10d}   "
        f"{breakdown}"
    )


#
# Also summarize how concentrated this phenomenon is.
#
print()
print("CONCENTRATION")
print("--------------------------------------------------------------------------")

total = len(output_rows)
running = 0

for rank, ((hostname, fee_id), info) in enumerate(ranked, start=1):

    running += info["n_transitions"]

    fraction = running / total if total else 0.0

    print(
        f"Top {rank:3d} FEEs : "
        f"{running:6d} / {total:6d} transitions "
        f"({100.0 * fraction:7.3f}%)"
    )

    #
    # Enough output once we have shown the first 20 and,
    # independently, reached 99% of all transitions.
    #
    if rank >= 20 and fraction >= 0.99:
        break


print()
print(f"Wrote: {OUTPUT}")
print("==========================================================================")
