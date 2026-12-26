#! /cvmfs/sphenix.sdcc.bnl.gov/alma9.2-gcc-14.2.0/opt/sphenix/core/bin/python3

import csv
import math
import os
from collections import Counter, defaultdict


PROCESSED_DIR = "processed"

IDENTITY_COLUMNS = {
    "timestamp",
    "hostname",
    "fee_id",
}

FEE_COLUMNS = {
    "rx_ready",
    "elink_enabled",
    "elink_latched",
    "elink_invalid",
}

MAX_PRINT_VALUES = 100


def read_value(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None

    if math.isnan(value):
        return None

    return value


def pretty_value(value):
    if value.is_integer():
        return str(int(value))
    return str(value)


def main():

    run_dirs = []

    for name in os.listdir(PROCESSED_DIR):
        if not name.startswith("run_"):
            continue

        try:
            run_number = int(name[4:])
        except ValueError:
            continue

        filename = os.path.join(
            PROCESSED_DIR,
            name,
            "tpc_historian.csv",
        )

        if os.path.isfile(filename):
            run_dirs.append((run_number, filename))

    run_dirs.sort()

    column_counts = defaultdict(Counter)
    column_total = Counter()
    column_nan = Counter()

    column_first_run = {}
    column_last_run = {}
    column_runs = defaultdict(set)

    fee_counts = defaultdict(
        lambda: defaultdict(Counter)
    )

    all_measurement_columns = set()

    total_rows = 0

    for irun, (run_number, filename) in enumerate(run_dirs, start=1):

        if irun % 100 == 0:
            print(
                f"Processed {irun}/{len(run_dirs)} runs "
                f"(currently run {run_number})"
            )

        finite_columns_this_run = set()

        with open(filename, "r", newline="") as f:

            reader = csv.DictReader(f)

            measurement_columns = [
                column
                for column in reader.fieldnames
                if column not in IDENTITY_COLUMNS
            ]

            all_measurement_columns.update(measurement_columns)

            for row in reader:

                total_rows += 1

                hostname = row["hostname"]
                fee_id = int(row["fee_id"])
                fee_key = (hostname, fee_id)

                for column in measurement_columns:

                    column_total[column] += 1

                    value = read_value(row[column])

                    if value is None:
                        column_nan[column] += 1
                        continue

                    column_counts[column][value] += 1
                    finite_columns_this_run.add(column)

                    if column in FEE_COLUMNS:
                        fee_counts[column][fee_key][value] += 1

        for column in finite_columns_this_run:

            column_runs[column].add(run_number)

            if column not in column_first_run:
                column_first_run[column] = run_number

            column_last_run[column] = run_number

    print()
    print("========================================")
    print("TPC HISTORIAN OBSERVATION INVENTORY")
    print("========================================")
    print(f"Runs examined: {len(run_dirs)}")
    print(f"Rows examined: {total_rows}")
    print()

    for column in sorted(all_measurement_columns):

        total = column_total[column]
        missing = column_nan[column]
        finite = total - missing

        print("----------------------------------------")
        print(column)
        print("----------------------------------------")
        print(f"Total observations:  {total}")
        print(f"Finite observations: {finite}")
        print(f"NaN observations:    {missing}")

        if total:
            print(
                f"NaN fraction:        "
                f"{missing / total:.6f}"
            )

        print(
            f"Distinct finite values: "
            f"{len(column_counts[column])}"
        )

        if finite:
            print(
                f"Runs with data:       "
                f"{len(column_runs[column])}"
            )
            print(
                f"First run with data:  "
                f"{column_first_run[column]}"
            )
            print(
                f"Last run with data:   "
                f"{column_last_run[column]}"
            )

        values = column_counts[column]

        if len(values) <= MAX_PRINT_VALUES:

            print()
            print("Value histogram:")

            for value in sorted(values):
                count = values[value]
                fraction = count / finite if finite else 0.0

                print(
                    f"  {pretty_value(value):>12s} : "
                    f"{count:12d}  "
                    f"({fraction:.8f})"
                )

        elif values:

            print()
            print(
                "Histogram suppressed "
                f"({len(values)} distinct values)"
            )

            print(
                f"Minimum value: {pretty_value(min(values))}"
            )
            print(
                f"Maximum value: {pretty_value(max(values))}"
            )

        print()

    print("========================================")
    print("PER-FEE SUMMARY")
    print("========================================")

    for column in sorted(FEE_COLUMNS):

        print()
        print(f"--- {column} ---")

        interesting = []

        for fee_key, counts in fee_counts[column].items():

            total = sum(counts.values())

            if len(counts) > 1:
                interesting.append(
                    (fee_key, total, counts)
                )

        print(
            f"FEEs with more than one finite value: "
            f"{len(interesting)}"
        )

        for (hostname, fee_id), total, counts in sorted(interesting):

            values = ", ".join(
                f"{pretty_value(value)}:{count}"
                for value, count in sorted(counts.items())
            )

            print(
                f"  {hostname} fee {fee_id:2d} : "
                f"{values}"
            )


if __name__ == "__main__":
    main()
