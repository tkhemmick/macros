#!/usr/bin/env python3

import json
import os


STANDBY_FILE = "tpc_standby_reference_times.json"
BEAM_FILE = "tpc_beam_period_times.json"
OUTPUT_FILE = "tpc_standby_beam_periods.json"


def load_json(filename):
    with open(filename, "r") as infile:
        return json.load(infile)


def classify_time(timestamp, beam_periods):

    matches = []

    for period, definition in beam_periods.items():

        begin_time = int(definition["begin_time"])
        end_time = int(definition["end_time"])

        if begin_time <= timestamp <= end_time:
            matches.append(period)

    if len(matches) > 1:
        raise RuntimeError(
            f"Timestamp {timestamp} belongs to multiple beam periods: "
            + ", ".join(matches)
        )

    if len(matches) == 1:
        return matches[0]

    return "GAP_OUTSIDE"


def main():

    standby = load_json(STANDBY_FILE)
    beam_periods = load_json(BEAM_FILE)

    # Accept either a bare list of standby records or a dictionary
    # containing the list under "intervals".
    if isinstance(standby, list):
        intervals = standby
    elif isinstance(standby, dict) and "intervals" in standby:
        intervals = standby["intervals"]
    else:
        raise RuntimeError(
            f"Unrecognized structure in {STANDBY_FILE}"
        )

    output = {
        "AuAu": [],
        "pp": [],
        "OO": [],
        "GAP_OUTSIDE": [],
    }

    seen_indices = set()

    for record in intervals:
        interval_index = int(record["index"])
        #interval_index = int(record["interval_index"])
        reference_time = int(record["reference_time"])

        if interval_index in seen_indices:
            raise RuntimeError(
                f"Duplicate interval_index {interval_index}"
            )

        seen_indices.add(interval_index)

        period = classify_time(
            reference_time,
            beam_periods,
        )

        if period not in output:
            raise RuntimeError(
                f"Unexpected beam-period name: {period}"
            )

        output[period].append(interval_index)

    # Sort for deterministic output.
    for period in output:
        output[period].sort()

    classified_total = sum(
        len(indices) for indices in output.values()
    )

    if classified_total != len(intervals):
        raise RuntimeError(
            "Classification count does not equal number of "
            "standby intervals"
        )

    tmp_file = OUTPUT_FILE + ".tmp"

    with open(tmp_file, "w") as outfile:
        json.dump(output, outfile, indent=2)
        outfile.write("\n")

    os.replace(tmp_file, OUTPUT_FILE)

    print()
    print("TPC STANDBY BEAM-PERIOD CLASSIFICATION COMPLETE")
    print("-----------------------------------------------")

    for period in ("AuAu", "pp", "OO", "GAP_OUTSIDE"):
        print(f"{period:12s}: {len(output[period]):4d}")

    print("------------------")
    print(f"{'TOTAL':12s}: {classified_total:4d}")
    print()
    print(f"Wrote: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
