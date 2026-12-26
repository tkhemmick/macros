#!/usr/bin/env python3

import csv
import json
import os
import statistics
from collections import defaultdict


NAPP_FILE = "tpc_gem_napp.csv"
BEAM_FILE = "tpc_standby_beam_periods.json"
OUTPUT_FILE = "tpc_gem_plateaus.csv"

MEDIAN_WINDOW = 5
LEVEL_TOLERANCE = 0.20
MIN_POINTS = 5

BEAM_PERIODS = ("AuAu", "pp", "OO")


def running_median(values, window):

    half = window // 2
    result = []

    for i in range(len(values)):

        lo = max(0, i - half)
        hi = min(len(values), i + half + 1)

        result.append(
            statistics.median(values[lo:hi])
        )

    return result


def candidate_segments(smoothed):

    if not smoothed:
        return []

    segments = []
    current = [0]

    for i in range(1, len(smoothed)):

        current_values = [
            smoothed[j] for j in current
        ]

        current_level = statistics.median(
            current_values
        )

        if abs(smoothed[i] - current_level) <= LEVEL_TOLERANCE:
            current.append(i)

        else:
            segments.append(current)
            current = [i]

    segments.append(current)

    return segments


def merge_short_segments(segments, smoothed):

    # Repeatedly remove short candidate segments.
    # A short segment is merged with the neighboring segment whose
    # smoothed median level is closest.

    while True:

        short_index = None

        for i, segment in enumerate(segments):
            if len(segment) < MIN_POINTS:
                short_index = i
                break

        if short_index is None:
            break

        i = short_index

        # Only segment: nothing sensible to merge.
        if len(segments) == 1:
            break

        current_level = statistics.median(
            [smoothed[j] for j in segments[i]]
        )

        if i == 0:
            target = 1

        elif i == len(segments) - 1:
            target = i - 1

        else:
            left_level = statistics.median(
                [smoothed[j] for j in segments[i - 1]]
            )

            right_level = statistics.median(
                [smoothed[j] for j in segments[i + 1]]
            )

            if abs(current_level - left_level) <= \
               abs(current_level - right_level):
                target = i - 1
            else:
                target = i + 1

        if target < i:
            segments[target].extend(segments[i])
            segments[target].sort()
            del segments[i]

        else:
            segments[target].extend(segments[i])
            segments[target].sort()
            del segments[i]

    return segments


def build_plateaus(records):

    records = sorted(
        records,
        key=lambda r: r["reference_time"]
    )

    values = [r["N_app"] for r in records]

    smoothed = running_median(
        values,
        MEDIAN_WINDOW
    )

    segments = candidate_segments(smoothed)

    segments = merge_short_segments(
        segments,
        smoothed
    )

    plateaus = []

    for segment in segments:

        original_values = [
            records[i]["N_app"]
            for i in segment
        ]

        segment_records = [
            records[i]
            for i in segment
        ]

        segment_records.sort(
            key=lambda r: r["reference_time"]
        )

        plateau = {
            "begin_time":
                segment_records[0]["reference_time"],

            "end_time":
                segment_records[-1]["reference_time"],

            "begin_interval":
                segment_records[0]["interval_index"],

            "end_interval":
                segment_records[-1]["interval_index"],

            "n_points":
                len(segment),

            "N_app_plateau":
                statistics.median(original_values),

            "N_app_min":
                min(original_values),

            "N_app_max":
                max(original_values),
        }

        plateaus.append(plateau)

    plateaus.sort(
        key=lambda p: p["begin_time"]
    )

    return plateaus


def main():

    # ------------------------------------------------------------
    # Read beam-period interval membership.
    # ------------------------------------------------------------

    with open(BEAM_FILE, "r") as infile:
        beam_data = json.load(infile)

    interval_to_period = {}

    for period in BEAM_PERIODS:

        if period not in beam_data:
            raise RuntimeError(
                f"Missing beam period {period} in {BEAM_FILE}"
            )

        for interval_index in beam_data[period]:

            interval_index = int(interval_index)

            if interval_index in interval_to_period:
                raise RuntimeError(
                    f"Interval {interval_index} appears "
                    f"in more than one beam period"
                )

            interval_to_period[interval_index] = period

    # ------------------------------------------------------------
    # Read N_app observations.
    # ------------------------------------------------------------

    histories = defaultdict(list)

    with open(NAPP_FILE, "r", newline="") as infile:

        reader = csv.DictReader(infile)

        for row in reader:

            interval_index = int(
                row["interval_index"]
            )

            # GAP_OUTSIDE observations are deliberately ignored
            # for plateau construction.
            if interval_index not in interval_to_period:
                continue

            period = interval_to_period[
                interval_index
            ]

            ch_name = row["ch_name"]

            record = {
                "interval_index":
                    interval_index,

                "reference_time":
                    int(row["reference_time"]),

                "N_app":
                    float(row["N_app"]),

                "ground_path_exception":
                    int(row["ground_path_exception"]),
            }

            histories[(period, ch_name)].append(
                record
            )

    # ------------------------------------------------------------
    # Extract plateaus.
    # ------------------------------------------------------------

    all_rows = []

    for (period, ch_name), records in sorted(
        histories.items()
    ):

        # S.12.R1 values are retained in the source data but are
        # not interpreted as local GEM N_app.
        if any(
            r["ground_path_exception"]
            for r in records
        ):
            continue

        plateaus = build_plateaus(records)

        if not plateaus:
            continue

        highest_level = max(
            p["N_app_plateau"]
            for p in plateaus
        )

        for plateau_index, plateau in enumerate(
            plateaus
        ):

            row = {
                "beam_period": period,
                "ch_name": ch_name,
                "plateau_index": plateau_index,
                **plateau,
                "is_highest":
                    int(
                        plateau["N_app_plateau"]
                        == highest_level
                    ),
            }

            all_rows.append(row)

    # ------------------------------------------------------------
    # Write output atomically.
    # ------------------------------------------------------------

    fieldnames = [
        "beam_period",
        "ch_name",
        "plateau_index",
        "begin_time",
        "end_time",
        "begin_interval",
        "end_interval",
        "n_points",
        "N_app_plateau",
        "N_app_min",
        "N_app_max",
        "is_highest",
    ]

    tmp_file = OUTPUT_FILE + ".tmp"

    with open(
        tmp_file,
        "w",
        newline=""
    ) as outfile:

        writer = csv.DictWriter(
            outfile,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(all_rows)

    os.replace(tmp_file, OUTPUT_FILE)

    # ------------------------------------------------------------
    # Summary.
    # ------------------------------------------------------------

    print()
    print("TPC GEM PLATEAU BUILD COMPLETE")
    print("------------------------------")
    print(f"median window   : {MEDIAN_WINDOW}")
    print(f"level tolerance : {LEVEL_TOLERANCE}")
    print(f"minimum points  : {MIN_POINTS}")
    print()

    for period in BEAM_PERIODS:

        period_rows = [
            r for r in all_rows
            if r["beam_period"] == period
        ]

        gems = {
            r["ch_name"]
            for r in period_rows
        }

        highest = sum(
            r["is_highest"]
            for r in period_rows
        )

        print(
            f"{period:4s} : "
            f"{len(gems):3d} GEMs, "
            f"{len(period_rows):4d} plateaus, "
            f"{highest:3d} highest"
        )

    print()
    print(f"Wrote: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
