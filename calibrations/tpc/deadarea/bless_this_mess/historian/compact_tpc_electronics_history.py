#! /cvmfs/sphenix.sdcc.bnl.gov/alma9.2-gcc-14.2.0/opt/sphenix/core/bin/python3

import csv
import math
import os


PROCESSED_DIR = "processed"
INPUT_NAME = "tpc_historian.csv"
OUTPUT_NAME = "electronics_history.csv"


def read_value(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None

    if math.isnan(value):
        return None

    return value


def value_label(value):
    if value is None:
        return "NaN"

    if value.is_integer():
        return str(int(value))

    return str(value)


def write_state(writer, hostname, fee_id, state):
    writer.writerow(
        [
            hostname,
            fee_id,
            state["begin_time"],
            state["end_time"],
            value_label(state["rx_ready"]),
            value_label(state["elink_enabled"]),
            state["n_samples"],
        ]
    )


def compact_run(filename, output_filename):

    #
    # Current state for each physical FEE.
    #
    # key = (hostname, fee_id)
    #
    current = {}

    n_input_rows = 0
    n_output_rows = 0

    with open(filename, "r", newline="") as fin, \
         open(output_filename, "w", newline="") as fout:

        reader = csv.DictReader(fin)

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

        writer = csv.writer(fout)

        writer.writerow(
            [
                "hostname",
                "fee_id",
                "begin_time",
                "end_time",
                "rx_ready",
                "elink_enabled",
                "n_samples",
            ]
        )

        for row in reader:

            n_input_rows += 1

            timestamp = int(float(row["timestamp"]))
            hostname = row["hostname"]
            fee_id = int(row["fee_id"])

            rx = read_value(row["rx_ready"])
            elink = read_value(row["elink_enabled"])

            key = (hostname, fee_id)
            new_pair = (rx, elink)

            if key not in current:

                current[key] = {
                    "begin_time": timestamp,
                    "end_time": timestamp,
                    "rx_ready": rx,
                    "elink_enabled": elink,
                    "n_samples": 1,
                }

                continue

            state = current[key]

            old_pair = (
                state["rx_ready"],
                state["elink_enabled"],
            )

            if new_pair == old_pair:

                state["end_time"] = timestamp
                state["n_samples"] += 1
                continue

            #
            # Observed state changed.
            # Write the completed state exactly as observed.
            #
            write_state(
                writer,
                hostname,
                fee_id,
                state,
            )

            n_output_rows += 1

            current[key] = {
                "begin_time": timestamp,
                "end_time": timestamp,
                "rx_ready": rx,
                "elink_enabled": elink,
                "n_samples": 1,
            }

        #
        # Flush the final state for every FEE.
        #
        for (hostname, fee_id), state in sorted(
            current.items()
        ):

            write_state(
                writer,
                hostname,
                fee_id,
                state,
            )

            n_output_rows += 1

    return n_input_rows, n_output_rows, len(current)


def main():

    run_dirs = []

    for name in os.listdir(PROCESSED_DIR):

        if not name.startswith("run_"):
            continue

        try:
            run_number = int(name[4:])
        except ValueError:
            continue

        run_dir = os.path.join(PROCESSED_DIR, name)

        input_filename = os.path.join(
            run_dir,
            INPUT_NAME,
        )

        if not os.path.isfile(input_filename):
            continue

        output_filename = os.path.join(
            run_dir,
            OUTPUT_NAME,
        )

        run_dirs.append(
            (
                run_number,
                input_filename,
                output_filename,
            )
        )

    run_dirs.sort()

    total_input = 0
    total_output = 0

    print()
    print("========================================")
    print("TPC ELECTRONICS HISTORY COMPACTION")
    print("========================================")
    print(f"Runs found: {len(run_dirs)}")
    print()

    for irun, (
        run_number,
        input_filename,
        output_filename,
    ) in enumerate(run_dirs, start=1):

        n_input, n_output, n_fees = compact_run(
            input_filename,
            output_filename,
        )

        total_input += n_input
        total_output += n_output

        print(
            f"{irun:4d}/{len(run_dirs)}  "
            f"run {run_number:6d} : "
            f"{n_input:9d} -> "
            f"{n_output:7d} rows, "
            f"{n_fees:3d} FEEs"
        )

    print()
    print("========================================")
    print("COMPACTION COMPLETE")
    print("========================================")
    print(f"Runs processed : {len(run_dirs)}")
    print(f"Input rows     : {total_input}")
    print(f"Output rows    : {total_output}")

    if total_input:
        print(
            f"Fraction kept  : "
            f"{total_output / total_input:.8f}"
        )
        print(
            f"Compression    : "
            f"{total_input / total_output:.2f}x"
            if total_output
            else "Compression    : undefined"
        )

    print()
    print(
        f"Each run now contains "
        f"{OUTPUT_NAME}"
    )
    print()
    print("No electronics states were interpreted.")
    print("No short excursions were suppressed.")


if __name__ == "__main__":
    main()
