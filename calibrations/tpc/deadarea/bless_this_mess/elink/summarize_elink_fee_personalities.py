#!/usr/bin/env python3

import csv
import glob
import re
from collections import Counter, defaultdict


FILES = "processed/run_*/electronics_history.csv"
OUTPUT = "elink_fee_personalities.csv"


def read_value(s):
    if s == "" or s.lower() == "nan":
        return None
    return int(float(s))


def get_run_number(filename):
    m = re.search(r"run_(\d+)", filename)
    if not m:
        raise RuntimeError(f"Cannot determine run number from {filename}")
    return int(m.group(1))


#
# One entry per physical FEE.
#
fees = defaultdict(lambda: {
    "samples": Counter(),
    "runs_by_state": defaultdict(set),
    "intermediate_runs": set(),
    "runs": set(),
    "transitions": Counter(),
    "finite_changes": 0,
})


n_files = 0
n_fee_runs = 0


for filename in sorted(glob.glob(FILES)):

    n_files += 1
    run = get_run_number(filename)

    #
    # Collect each FEE history within this run.
    #
    histories = defaultdict(list)

    with open(filename, newline="") as f:

        reader = csv.DictReader(f)

        for row in reader:

            key = (row["hostname"], int(row["fee_id"]))

            histories[key].append({
                "begin": int(row["begin_time"]),
                "rx": read_value(row["rx_ready"]),
                "elink": read_value(row["elink_enabled"]),
                "n_samples": int(row["n_samples"]),
            })

    for key, history in histories.items():

        n_fee_runs += 1

        history.sort(key=lambda x: x["begin"])

        info = fees[key]
        info["runs"].add(run)

        #
        # Sample and run occupancy.
        #
        for x in history:

            state = x["elink"]

            if state is None:
                continue

            nsamp = x["n_samples"]

            info["samples"][state] += nsamp
            info["runs_by_state"][state].add(run)

            if 0 < state < 32:
                info["intermediate_runs"].add(run)

        #
        # Consecutive observed transitions.
        #
        # IMPORTANT:
        # NaN breaks the chain.  We do not invent transitions
        # across periods where e-link status was unavailable.
        #
        previous = None

        for x in history:

            state = x["elink"]

            if state is None:
                previous = None
                continue

            if previous is not None and state != previous:

                info["transitions"][(previous, state)] += 1

                if (
                    0 < previous < 32 and
                    0 < state < 32
                ):
                    info["finite_changes"] += 1

            previous = state


#
# Build output rows.
#
rows = []

for (hostname, fee_id), info in sorted(fees.items()):

    samples = info["samples"]

    samples_32 = samples[32]
    samples_0 = samples[0]

    intermediate_states = sorted(
        state for state in samples
        if 0 < state < 32
    )

    samples_intermediate = sum(
        samples[state] for state in intermediate_states
    )

    total_samples = sum(samples.values())

    #
    # Dominant intermediate state by samples.
    #
    dominant_state = None
    dominant_samples = 0
    dominant_fraction = 0.0

    if intermediate_states:

        dominant_state = max(
            intermediate_states,
            key=lambda state: samples[state]
        )

        dominant_samples = samples[dominant_state]

        if samples_intermediate > 0:
            dominant_fraction = (
                dominant_samples / samples_intermediate
            )

    #
    # Dominant intermediate state by number of runs.
    #
    dominant_run_state = None
    dominant_run_count = 0

    if intermediate_states:

        dominant_run_state = max(
            intermediate_states,
            key=lambda state: len(info["runs_by_state"][state])
        )

        dominant_run_count = len(
            info["runs_by_state"][dominant_run_state]
        )

    #
    # Transition summaries.
    #
    transitions = info["transitions"]

    t_32_0 = transitions[(32, 0)]
    t_0_32 = transitions[(0, 32)]

    t_intermediate_0 = sum(
        count
        for (old, new), count in transitions.items()
        if 0 < old < 32 and new == 0
    )

    t_0_intermediate = sum(
        count
        for (old, new), count in transitions.items()
        if old == 0 and 0 < new < 32
    )

    #
    # Human-readable intermediate-state occupancy.
    #
    state_breakdown = ";".join(
        f"{state}:"
        f"samples={samples[state]},"
        f"runs={len(info['runs_by_state'][state])}"
        for state in intermediate_states
    )

    other_states = [
        state for state in intermediate_states
        if state != dominant_state
    ]

    rows.append({
        "hostname": hostname,
        "fee_id": fee_id,

        "n_runs": len(info["runs"]),

        "total_samples": total_samples,
        "samples_32": samples_32,
        "samples_0": samples_0,
        "samples_intermediate": samples_intermediate,

        "dominant_intermediate_state":
            "" if dominant_state is None else dominant_state,

        "dominant_intermediate_samples":
            dominant_samples,

        "dominant_intermediate_fraction":
            dominant_fraction,

        "dominant_intermediate_run_state":
            "" if dominant_run_state is None
            else dominant_run_state,

        "dominant_intermediate_run_count":
            dominant_run_count,

        "other_intermediate_states":
            ",".join(str(x) for x in other_states),

        "n_distinct_intermediate_states":
            len(intermediate_states),

        "runs_with_32":
            len(info["runs_by_state"][32]),

        "runs_with_0":
            len(info["runs_by_state"][0]),

        "runs_with_intermediate":
            len(info["intermediate_runs"]),

        "transitions_32_to_0":
            t_32_0,

        "transitions_0_to_32":
            t_0_32,

        "transitions_intermediate_to_0":
            t_intermediate_0,

        "transitions_0_to_intermediate":
            t_0_intermediate,

        "intermediate_state_changes":
            info["finite_changes"],

        "intermediate_state_breakdown":
            state_breakdown,
    })


#
# Write all physical FEEs.
#
fields = [
    "hostname",
    "fee_id",
    "n_runs",

    "total_samples",
    "samples_32",
    "samples_0",
    "samples_intermediate",

    "dominant_intermediate_state",
    "dominant_intermediate_samples",
    "dominant_intermediate_fraction",

    "dominant_intermediate_run_state",
    "dominant_intermediate_run_count",

    "other_intermediate_states",
    "n_distinct_intermediate_states",

    "runs_with_32",
    "runs_with_0",
    "runs_with_intermediate",

    "transitions_32_to_0",
    "transitions_0_to_32",

    "transitions_intermediate_to_0",
    "transitions_0_to_intermediate",

    "intermediate_state_changes",

    "intermediate_state_breakdown",
]


with open(OUTPUT, "w", newline="") as f:

    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)


#
# Useful stdout summary.
#
interesting = [
    row for row in rows
    if row["samples_intermediate"] > 0
]

#
# Rank primarily by intermediate exposure.
#
interesting.sort(
    key=lambda row: row["samples_intermediate"],
    reverse=True
)


print()
print("==========================================================================")
print("TPC E-LINK FEE PERSONALITY SUMMARY")
print("==========================================================================")
print(f"Run files scanned          : {n_files}")
print(f"FEE/run histories          : {n_fee_runs}")
print(f"Physical FEEs              : {len(rows)}")
print(f"FEEs with intermediates    : {len(interesting)}")
print()

print("MOST IMPORTANT INTERMEDIATE-STATE FEEs")
print("--------------------------------------------------------------------------")
print(
    "FEE              "
    "samples       dom   frac     "
    "runs  run-dom/run-count   "
    "nstates  changes"
)
print("--------------------------------------------------------------------------")

for row in interesting[:100]:

    hostname = row["hostname"]
    fee_id = row["fee_id"]

    dom = row["dominant_intermediate_state"]
    frac = row["dominant_intermediate_fraction"]

    run_dom = row["dominant_intermediate_run_state"]
    run_count = row["dominant_intermediate_run_count"]

    print(
        f"{hostname:8s} fee{fee_id:02d} "
        f"{row['samples_intermediate']:10d}   "
        f"{str(dom):>3s}  "
        f"{frac:7.4f}   "
        f"{row['runs_with_intermediate']:5d}   "
        f"{str(run_dom):>3s}/{run_count:<5d}   "
        f"{row['n_distinct_intermediate_states']:7d}   "
        f"{row['intermediate_state_changes']:7d}"
    )


print()
print("TRANSITION CHARACTER OF SAME FEEs")
print("--------------------------------------------------------------------------")
print(
    "FEE               32->0   0->32   "
    "mid->0   0->mid   mid-changes"
)
print("--------------------------------------------------------------------------")

for row in interesting[:100]:

    print(
        f"{row['hostname']:8s} fee{row['fee_id']:02d} "
        f"{row['transitions_32_to_0']:7d} "
        f"{row['transitions_0_to_32']:7d} "
        f"{row['transitions_intermediate_to_0']:8d} "
        f"{row['transitions_0_to_intermediate']:8d} "
        f"{row['intermediate_state_changes']:11d}"
    )


print()
print(f"Wrote: {OUTPUT}")
print("==========================================================================")
