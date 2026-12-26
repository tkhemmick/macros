#! /cvmfs/sphenix.sdcc.bnl.gov/alma9.2-gcc-14.2.0/opt/sphenix/core/bin/python3

import csv
import math
import os
from collections import Counter, defaultdict


PROCESSED_DIR = "processed"

OUTPUT_SUMMARY = "rx_elink_correlation_summary.csv"
OUTPUT_BY_FEE = "rx_elink_correlation_by_fee.csv"
OUTPUT_BY_RUN = "rx_elink_correlation_by_run.csv"


def read_value(text):
    """
    Match the convention used by inventory_tpc_historian.py:
    malformed values and NaN are represented internally as None.
    """
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None

    if math.isnan(value):
        return None

    return value


def value_label(value):
    """
    Stable human-readable representation for CSV and printed output.
    """
    if value is None:
        return "NaN"

    if value.is_integer():
        return str(int(value))

    return str(value)


def sort_value(value):
    """
    Sort finite values numerically and put NaN last.
    """
    if value is None:
        return (1, 0.0)

    return (0, value)


def sort_pair(pair):
    rx, elink = pair
    return (sort_value(rx), sort_value(elink))


def print_joint_table(title, counts):
    """
    Print one joint RX/elink distribution.
    """
    total = sum(counts.values())

    print()
    print("========================================")
    print(title)
    print("========================================")
    print(f"Total observations: {total}")
    print()

    print(
        f"{'RX':>8s} "
        f"{'ELINK':>8s} "
        f"{'COUNT':>14s} "
        f"{'FRACTION':>14s}"
    )

    for (rx, elink), count in sorted(
        counts.items(),
        key=lambda item: sort_pair(item[0]),
    ):
        fraction = count / total if total else 0.0

        print(
            f"{value_label(rx):>8s} "
            f"{value_label(elink):>8s} "
            f"{count:14d} "
            f"{fraction:14.10f}"
        )


def print_elink_given_rx(counts):
    """
    Print P(elink | RX).
    """
    grouped = defaultdict(Counter)

    for (rx, elink), count in counts.items():
        grouped[rx][elink] += count

    print()
    print("========================================")
    print("ELINK DISTRIBUTION CONDITIONED ON RX")
    print("========================================")

    for rx in sorted(grouped, key=sort_value):

        elink_counts = grouped[rx]
        total = sum(elink_counts.values())

        print()
        print(f"RX = {value_label(rx)}")
        print(f"Total = {total}")

        for elink, count in sorted(
            elink_counts.items(),
            key=lambda item: sort_value(item[0]),
        ):
            fraction = count / total if total else 0.0

            print(
                f"  elink={value_label(elink):>8s} : "
                f"{count:14d}  "
                f"({fraction:.10f})"
            )


def print_rx_given_elink(counts):
    """
    Print P(RX | elink).
    """
    grouped = defaultdict(Counter)

    for (rx, elink), count in counts.items():
        grouped[elink][rx] += count

    print()
    print("========================================")
    print("RX DISTRIBUTION CONDITIONED ON ELINK")
    print("========================================")

    for elink in sorted(grouped, key=sort_value):

        rx_counts = grouped[elink]
        total = sum(rx_counts.values())

        print()
        print(f"ELINK = {value_label(elink)}")
        print(f"Total = {total}")

        for rx, count in sorted(
            rx_counts.items(),
            key=lambda item: sort_value(item[0]),
        ):
            fraction = count / total if total else 0.0

            print(
                f"  RX={value_label(rx):>8s} : "
                f"{count:14d}  "
                f"({fraction:.10f})"
            )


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

    # Global joint distribution:
    #
    #     (rx_ready, elink_enabled) -> count
    #
    global_counts = Counter()

    # Same information retained independently by run and by FEE.
    #
    # We are intentionally NOT deciding which combinations are
    # interesting.  These files simply preserve provenance for
    # whatever populations we choose to investigate next.
    run_counts = defaultdict(Counter)
    fee_counts = defaultdict(Counter)

    total_rows = 0

    for irun, (run_number, filename) in enumerate(
        run_dirs,
        start=1,
    ):

        if irun % 100 == 0:
            print(
                f"Processed {irun}/{len(run_dirs)} runs "
                f"(currently run {run_number})"
            )

        with open(filename, "r", newline="") as f:

            reader = csv.DictReader(f)

            required = {
                "timestamp",
                "hostname",
                "fee_id",
                "rx_ready",
                "elink_enabled",
            }

            missing = required - set(reader.fieldnames)

            if missing:
                raise RuntimeError(
                    f"{filename} is missing columns: "
                    f"{sorted(missing)}"
                )

            for row in reader:

                total_rows += 1

                timestamp = int(float(row["timestamp"]))
                hostname = row["hostname"]
                fee_id = int(row["fee_id"])

                rx = read_value(row["rx_ready"])
                elink = read_value(row["elink_enabled"])

                pair = (rx, elink)

                global_counts[pair] += 1
                run_counts[run_number][pair] += 1
                fee_counts[(hostname, fee_id)][pair] += 1

    print()
    print("========================================")
    print("TPC RX / ELINK CORRELATION")
    print("========================================")
    print(f"Runs examined: {len(run_dirs)}")
    print(f"Rows examined: {total_rows}")

    print_joint_table(
        "GLOBAL RX / ELINK JOINT DISTRIBUTION",
        global_counts,
    )

    print_elink_given_rx(global_counts)
    print_rx_given_elink(global_counts)

    #
    # Global summary CSV
    #
    with open(OUTPUT_SUMMARY, "w", newline="") as f:

        writer = csv.writer(f)

        writer.writerow(
            [
                "rx_ready",
                "elink_enabled",
                "count",
                "fraction_all",
                "fraction_given_rx",
                "fraction_given_elink",
            ]
        )

        rx_totals = Counter()
        elink_totals = Counter()

        for (rx, elink), count in global_counts.items():
            rx_totals[rx] += count
            elink_totals[elink] += count

        for (rx, elink), count in sorted(
            global_counts.items(),
            key=lambda item: sort_pair(item[0]),
        ):

            writer.writerow(
                [
                    value_label(rx),
                    value_label(elink),
                    count,
                    count / total_rows if total_rows else 0.0,
                    count / rx_totals[rx]
                    if rx_totals[rx]
                    else 0.0,
                    count / elink_totals[elink]
                    if elink_totals[elink]
                    else 0.0,
                ]
            )

    #
    # Per-FEE CSV
    #
    with open(OUTPUT_BY_FEE, "w", newline="") as f:

        writer = csv.writer(f)

        writer.writerow(
            [
                "hostname",
                "fee_id",
                "rx_ready",
                "elink_enabled",
                "count",
                "fraction_fee",
            ]
        )

        for (hostname, fee_id), counts in sorted(
            fee_counts.items()
        ):

            fee_total = sum(counts.values())

            for (rx, elink), count in sorted(
                counts.items(),
                key=lambda item: sort_pair(item[0]),
            ):

                writer.writerow(
                    [
                        hostname,
                        fee_id,
                        value_label(rx),
                        value_label(elink),
                        count,
                        count / fee_total if fee_total else 0.0,
                    ]
                )

    #
    # Per-run CSV
    #
    with open(OUTPUT_BY_RUN, "w", newline="") as f:

        writer = csv.writer(f)

        writer.writerow(
            [
                "run",
                "rx_ready",
                "elink_enabled",
                "count",
                "fraction_run",
            ]
        )

        for run_number, counts in sorted(run_counts.items()):

            run_total = sum(counts.values())

            for (rx, elink), count in sorted(
                counts.items(),
                key=lambda item: sort_pair(item[0]),
            ):

                writer.writerow(
                    [
                        run_number,
                        value_label(rx),
                        value_label(elink),
                        count,
                        count / run_total if run_total else 0.0,
                    ]
                )

    print()
    print("========================================")
    print("OUTPUT FILES")
    print("========================================")
    print(f"Global summary : {OUTPUT_SUMMARY}")
    print(f"By FEE         : {OUTPUT_BY_FEE}")
    print(f"By run         : {OUTPUT_BY_RUN}")
    print()
    print("No states have been classified.")
    print("No observations have been discarded.")


if __name__ == "__main__":
    main()
