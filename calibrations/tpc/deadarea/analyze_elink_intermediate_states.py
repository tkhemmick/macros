#!/usr/bin/env python3

import csv
import glob
import os
import re
from collections import Counter, defaultdict


FILES = "processed/run_*/electronics_history.csv"

#
# Detailed information for every physical FEE that ever has
# an intermediate e-link count.
#
fee_info = defaultdict(lambda: {
    "runs": set(),
    "values": Counter(),
    "samples": Counter(),
    "duration": Counter(),
    "first_run": None,
    "last_run": None,
})

#
# One record for each run/FEE containing an intermediate state.
#
run_fee_rows = []

#
# Global accounting.
#
global_values = Counter()
global_samples = Counter()
global_duration = Counter()

n_files = 0
n_fee_runs = 0
n_intermediate_fee_runs = 0


def read_value(s):
    if s == "" or s.lower() == "nan":
        return None
    return int(float(s))


def get_run_number(filename):
    m = re.search(r"run_(\d+)", filename)
    if not m:
        raise RuntimeError(f"Cannot determine run number from {filename}")
    return int(m.group(1))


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

        intermediate = [
            x for x in history
            if x["elink"] is not None and 0 < x["elink"] < 32
        ]

        if not intermediate:
            continue

        n_intermediate_fee_runs += 1

        info = fee_info[(hostname, fee_id)]
        info["runs"].add(run)

        if info["first_run"] is None or run < info["first_run"]:
            info["first_run"] = run

        if info["last_run"] is None or run > info["last_run"]:
            info["last_run"] = run

        #
        # Accounting of the intermediate states.
        #
        for x in intermediate:

            value = x["elink"]
            nsamp = x["n_samples"]

            #
            # IMPORTANT:
            # begin/end are timestamps of actual samples.
            # A state with one sample therefore has end-begin = 0.
            #
            # Since the native cadence is 15 seconds, exposure represented
            # by this compact state is n_samples * 15 seconds.
            #
            duration = nsamp * 15

            info["values"][value] += 1
            info["samples"][value] += nsamp
            info["duration"][value] += duration

            global_values[value] += 1
            global_samples[value] += nsamp
            global_duration[value] += duration

        #
        # Preserve the COMPLETE local trajectory, including 32, 0 and NaN.
        #
        trajectory = []

        for x in history:
            if x["elink"] is None:
                value = "NaN"
            else:
                value = str(x["elink"])

            trajectory.append(
                f"{value}"
                f"[{x['begin']}:{x['end']};n={x['n_samples']}]"
            )

        intermediate_values = sorted(
            set(x["elink"] for x in intermediate)
        )

        intermediate_samples = sum(
            x["n_samples"] for x in intermediate
        )

        intermediate_seconds = 15 * intermediate_samples

        run_fee_rows.append({
            "run": run,
            "hostname": hostname,
            "fee_id": fee_id,
            "first_intermediate_time":
                min(x["begin"] for x in intermediate),
            "last_intermediate_time":
                max(x["end"] for x in intermediate),
            "intermediate_values":
                ",".join(str(x) for x in intermediate_values),
            "intermediate_samples": intermediate_samples,
            "intermediate_seconds": intermediate_seconds,
            "trajectory": " -> ".join(trajectory),
        })


#
# Write the run-by-run atlas.
#
with open("elink_intermediate_by_run.csv", "w", newline="") as f:

    fields = [
        "run",
        "hostname",
        "fee_id",
        "first_intermediate_time",
        "last_intermediate_time",
        "intermediate_values",
        "intermediate_samples",
        "intermediate_seconds",
        "trajectory",
    ]

    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()

    for row in sorted(
        run_fee_rows,
        key=lambda x: (x["run"], x["hostname"], x["fee_id"])
    ):
        writer.writerow(row)


#
# Write physical-FEE summary.
#
with open("elink_intermediate_by_fee.csv", "w", newline="") as f:

    fields = [
        "hostname",
        "fee_id",
        "n_runs",
        "first_run",
        "last_run",
        "intermediate_values",
        "intermediate_samples",
        "intermediate_seconds",
        "value_breakdown",
    ]

    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()

    for (hostname, fee_id), info in sorted(fee_info.items()):

        values = sorted(info["samples"])

        breakdown = ";".join(
            f"{v}:"
            f"states={info['values'][v]},"
            f"samples={info['samples'][v]},"
            f"seconds={info['duration'][v]}"
            for v in values
        )

        writer.writerow({
            "hostname": hostname,
            "fee_id": fee_id,
            "n_runs": len(info["runs"]),
            "first_run": info["first_run"],
            "last_run": info["last_run"],
            "intermediate_values":
                ",".join(str(v) for v in values),
            "intermediate_samples":
                sum(info["samples"].values()),
            "intermediate_seconds":
                sum(info["duration"].values()),
            "value_breakdown": breakdown,
        })


#
# Global summary.
#
total_intermediate_samples = sum(global_samples.values())
total_intermediate_seconds = sum(global_duration.values())

print()
print("============================================================")
print("TPC E-LINK INTERMEDIATE-STATE ATLAS")
print("============================================================")
print(f"Run files scanned                 : {n_files}")
print(f"FEE/run histories                 : {n_fee_runs}")
print(f"FEE/runs with intermediate states : {n_intermediate_fee_runs}")
print(f"Physical FEEs involved            : {len(fee_info)}")
print()
print(f"Intermediate samples              : {total_intermediate_samples}")
print(f"Intermediate FEE-seconds          : {total_intermediate_seconds}")
print(f"Intermediate FEE-hours            : "
      f"{total_intermediate_seconds / 3600.0:.3f}")
print()

print("INTERMEDIATE VALUE DISTRIBUTION")
print("------------------------------------------------------------")
print(" value       states        samples        hours")
print("------------------------------------------------------------")

for value in sorted(global_samples):

    print(
        f"{value:6d}"
        f"{global_values[value]:13d}"
        f"{global_samples[value]:15d}"
        f"{global_duration[value] / 3600.0:13.3f}"
    )

print()
print("MOST EXPOSED PHYSICAL FEEs")
print("------------------------------------------------------------")

ranking = sorted(
    fee_info.items(),
    key=lambda item: sum(item[1]["duration"].values()),
    reverse=True
)

for (hostname, fee_id), info in ranking[:50]:

    seconds = sum(info["duration"].values())
    values = ",".join(str(v) for v in sorted(info["samples"]))

    print(
        f"{hostname:8s} fee {fee_id:2d} : "
        f"{len(info['runs']):4d} runs  "
        f"{seconds / 3600.0:10.3f} hours  "
        f"values={values}"
    )

print()
print("Wrote: elink_intermediate_by_run.csv")
print("Wrote: elink_intermediate_by_fee.csv")
print("============================================================")
