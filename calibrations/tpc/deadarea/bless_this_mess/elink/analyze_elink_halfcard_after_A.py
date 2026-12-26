#!/usr/bin/env python3

import csv
import math
import os
from collections import defaultdict
from datetime import datetime, timezone


INPUT = "elink_store_instability_after_A.csv"

OUTPUT = "elink_halfcard_after_A.csv"

PROCESSED_DIR = "processed"

SAMPLE_SECONDS = 15


def read_value(s):
    try:
        x = float(s)
    except (ValueError, TypeError):
        return None

    if math.isnan(x):
        return None

    return int(round(x))


def fmt_time(t):
    if t is None:
        return "-"
    return datetime.fromtimestamp(
        int(t), tz=timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S")


def is_halfcard_or_worse(x):
    """
    A nonzero e-link count at or below half of the
    nominal 32-link FEE.

    Zero is deliberately NOT included here.  Zero is
    already an unambiguous dead-FEE state.
    """
    return x is not None and 1 <= x <= 16


# ----------------------------------------------------------------------
# Read the 25 surviving post-A (store, FEE) episodes.
# ----------------------------------------------------------------------

targets = []

with open(INPUT, newline="") as f:

    reader = csv.DictReader(f)

    for row in reader:

        runs = [
            int(x)
            for x in row["runs"].split(",")
            if x.strip()
        ]

        targets.append({
            "store": int(row["store"]),
            "cad_start": int(row["cad_start"]),
            "cad_stop": int(row["cad_stop"]),
            "hostname": row["hostname"].strip(),
            "fee_id": int(row["fee_id"]),
            "runs": sorted(runs),

            # Retain these only as useful context.
            "mid_to_mid_transitions":
                int(row["mid_to_mid_transitions"]),
        })


print("Post-A episodes:", len(targets))


# ----------------------------------------------------------------------
# Load only the compact-history rows needed for these episodes.
#
# We retain the run number explicitly.  A run boundary ALWAYS breaks
# a <=16 sequence.  We do not infer continuity between runs.
# ----------------------------------------------------------------------

histories = defaultdict(list)


for itarget, target in enumerate(targets, 1):

    key = (
        target["store"],
        target["hostname"],
        target["fee_id"],
    )

    for run in target["runs"]:

        filename = os.path.join(
            PROCESSED_DIR,
            f"run_{run}",
            "electronics_history.csv"
        )

        if not os.path.exists(filename):
            raise RuntimeError(
                f"Missing compact history: {filename}"
            )

        with open(filename, newline="") as f:

            reader = csv.DictReader(f)

            for row in reader:

                if row["hostname"].strip() != target["hostname"]:
                    continue

                if int(row["fee_id"]) != target["fee_id"]:
                    continue

                histories[key].append({
                    "run": run,
                    "begin_time": int(row["begin_time"]),
                    "end_time": int(row["end_time"]),
                    "elink":
                        read_value(row["elink_enabled"]),
                    "n_samples":
                        int(row["n_samples"]),
                })

    histories[key].sort(
        key=lambda x: (
            x["run"],
            x["begin_time"]
        )
    )

    print(
        f"Loaded {itarget:2d}/{len(targets)} : "
        f"store {target['store']:3d}  "
        f"{target['hostname']} "
        f"fee{target['fee_id']:02d}"
    )


# ----------------------------------------------------------------------
# Analyze one (store, FEE) episode.
#
# The important object here is a <=16 SEQUENCE:
#
#     16 x 3
#     12 x 4
#      8 x 2
#
# is ONE contiguous sequence of 9 samples.
#
# A value >16, zero, NaN, or a run boundary terminates the sequence.
# ----------------------------------------------------------------------

def analyze_episode(target, states):

    samples_le16 = 0

    min_nonzero_elink = None

    first_le16_time = None
    last_le16_time = None

    sequences = []

    # --------------------------------------------------------------
    # First collect simple exposure statistics.
    # --------------------------------------------------------------

    for state in states:

        elink = state["elink"]

        if elink is not None and elink > 0:

            if (
                min_nonzero_elink is None
                or elink < min_nonzero_elink
            ):
                min_nonzero_elink = elink


        if is_halfcard_or_worse(elink):

            samples_le16 += state["n_samples"]

            if first_le16_time is None:
                first_le16_time = state["begin_time"]

            # We use the beginning of the final 15-second sample
            # represented by this compact state.
            last_sample_time = (
                state["begin_time"]
                + (state["n_samples"] - 1)
                * SAMPLE_SECONDS
            )

            if (
                last_le16_time is None
                or last_sample_time > last_le16_time
            ):
                last_le16_time = last_sample_time


    # --------------------------------------------------------------
    # Build contiguous <=16 sequences.
    #
    # IMPORTANT:
    #
    # Different <=16 values remain part of the same sequence:
    #
    #       16 -> 12 -> 8
    #
    # But run boundaries always break the sequence.
    # --------------------------------------------------------------

    by_run = defaultdict(list)

    for state in states:
        by_run[state["run"]].append(state)


    for run in sorted(by_run):

        run_states = sorted(
            by_run[run],
            key=lambda x: x["begin_time"]
        )

        current = None


        def close_sequence():
            nonlocal current

            if current is not None:
                sequences.append(current)
                current = None


        for state in run_states:

            elink = state["elink"]

            if is_halfcard_or_worse(elink):

                if current is None:

                    current = {
                        "run": run,
                        "begin_time":
                            state["begin_time"],
                        "end_time":
                            state["end_time"],
                        "samples":
                            state["n_samples"],
                        "values": [elink],
                    }

                else:

                    current["end_time"] = (
                        state["end_time"]
                    )

                    current["samples"] += (
                        state["n_samples"]
                    )

                    current["values"].append(elink)

            else:
                close_sequence()

        # Run boundary terminates sequence even if the
        # following run begins <=16.
        close_sequence()


    # --------------------------------------------------------------
    # Sequence statistics.
    # --------------------------------------------------------------

    n_le16_sequences = len(sequences)

    n_multisample_le16_sequences = sum(
        1
        for seq in sequences
        if seq["samples"] > 1
    )


    if sequences:

        longest = max(
            sequences,
            key=lambda x: x["samples"]
        )

        max_contiguous_le16 = longest["samples"]

        max_contiguous_le16_seconds = (
            max_contiguous_le16
            * SAMPLE_SECONDS
        )

        longest_run = longest["run"]

        longest_begin_time = (
            longest["begin_time"]
        )

        longest_end_time = (
            longest["end_time"]
        )

        longest_values = ",".join(
            str(x)
            for x in longest["values"]
        )

    else:

        max_contiguous_le16 = 0
        max_contiguous_le16_seconds = 0

        longest_run = None
        longest_begin_time = None
        longest_end_time = None
        longest_values = ""


    return {
        "store": target["store"],
        "cad_start": target["cad_start"],
        "cad_stop": target["cad_stop"],

        "hostname": target["hostname"],
        "fee_id": target["fee_id"],

        "runs": ",".join(
            str(x)
            for x in target["runs"]
        ),

        "samples_le16":
            samples_le16,

        "max_contiguous_le16":
            max_contiguous_le16,

        "max_contiguous_le16_seconds":
            max_contiguous_le16_seconds,

        "n_le16_sequences":
            n_le16_sequences,

        "n_multisample_le16_sequences":
            n_multisample_le16_sequences,

        "min_nonzero_elink":
            (
                min_nonzero_elink
                if min_nonzero_elink is not None
                else ""
            ),

        "first_le16_time":
            (
                first_le16_time
                if first_le16_time is not None
                else ""
            ),

        "last_le16_time":
            (
                last_le16_time
                if last_le16_time is not None
                else ""
            ),

        "longest_le16_run":
            (
                longest_run
                if longest_run is not None
                else ""
            ),

        "longest_le16_begin_time":
            (
                longest_begin_time
                if longest_begin_time is not None
                else ""
            ),

        "longest_le16_end_time":
            (
                longest_end_time
                if longest_end_time is not None
                else ""
            ),

        "longest_le16_values":
            longest_values,

        "mid_to_mid_transitions":
            target["mid_to_mid_transitions"],

        "_sequences": sequences,
    }


# ----------------------------------------------------------------------
# Analyze all post-A episodes.
# ----------------------------------------------------------------------

results = []

for target in targets:

    key = (
        target["store"],
        target["hostname"],
        target["fee_id"],
    )

    result = analyze_episode(
        target,
        histories[key]
    )

    results.append(result)


# ----------------------------------------------------------------------
# Rank by the quantity we are now investigating:
#
#     longest contiguous sequence at 1 <= elink <= 16
#
# Total <=16 exposure is secondary.
#
# NO classification threshold is applied.
# ----------------------------------------------------------------------

results.sort(
    key=lambda x: (
        -x["max_contiguous_le16"],
        -x["samples_le16"],
        x["store"],
        x["hostname"],
        x["fee_id"],
    )
)


# ----------------------------------------------------------------------
# Write machine-readable result.
# ----------------------------------------------------------------------

fields = [
    "store",
    "cad_start",
    "cad_stop",

    "hostname",
    "fee_id",

    "runs",

    "samples_le16",

    "max_contiguous_le16",
    "max_contiguous_le16_seconds",

    "n_le16_sequences",
    "n_multisample_le16_sequences",

    "min_nonzero_elink",

    "first_le16_time",
    "last_le16_time",

    "longest_le16_run",
    "longest_le16_begin_time",
    "longest_le16_end_time",
    "longest_le16_values",

    "mid_to_mid_transitions",
]


with open(OUTPUT, "w", newline="") as f:

    writer = csv.DictWriter(
        f,
        fieldnames=fields
    )

    writer.writeheader()

    for result in results:

        writer.writerow({
            key: result[key]
            for key in fields
        })


# ----------------------------------------------------------------------
# Terminal report.
# ----------------------------------------------------------------------

print()
print("POST-A HALF-CARD-OR-WORSE ANALYSIS")
print("==================================")
print()

print(
    "A half-card-or-worse observation is defined as:"
)
print()
print(
    "    1 <= elink_enabled <= 16"
)
print()
print(
    "Zero is excluded because it is already an "
    "unambiguous dead-FEE state."
)
print()

print(
    "rank store FEE           total<=16 maxrun seconds "
    "seq multi min"
)

print(
    "---- ----- ------------- --------- ------ ------- "
    "--- ----- ---"
)


for rank, result in enumerate(results, 1):

    min_elink = result["min_nonzero_elink"]

    if min_elink == "":
        min_string = "-"
    else:
        min_string = str(min_elink)

    print(
        f"{rank:4d} "
        f"{result['store']:5d} "
        f"{result['hostname']} "
        f"fee{result['fee_id']:02d} "
        f"{result['samples_le16']:9d} "
        f"{result['max_contiguous_le16']:6d} "
        f"{result['max_contiguous_le16_seconds']:7d} "
        f"{result['n_le16_sequences']:3d} "
        f"{result['n_multisample_le16_sequences']:5d} "
        f"{min_string:>3s}"
    )


# ----------------------------------------------------------------------
# Show the actual longest sequence for episodes having >=2
# consecutive <=16 observations.
#
# This is diagnostic only.  It does NOT define a category.
# ----------------------------------------------------------------------

print()
print("LONGEST MULTI-SAMPLE <=16 SEQUENCES")
print("===================================")
print()


found = False

for result in results:

    if result["max_contiguous_le16"] < 2:
        continue

    found = True

    print(
        f"store {result['store']:3d}  "
        f"{result['hostname']} "
        f"fee{result['fee_id']:02d}  "
        f"samples={result['max_contiguous_le16']}  "
        f"seconds={result['max_contiguous_le16_seconds']}  "
        f"run={result['longest_le16_run']}  "
        f"begin={fmt_time(result['longest_le16_begin_time'])}  "
        f"values={result['longest_le16_values']}"
    )


if not found:
    print("none")


print()
print("Wrote :", OUTPUT)

print()
print("NO CLASS B THRESHOLD WAS APPLIED.")
print(
    "This script measures the <=16 persistence distribution only."
)
