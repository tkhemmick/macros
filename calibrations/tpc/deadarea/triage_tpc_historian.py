#! /cvmfs/sphenix.sdcc.bnl.gov/alma9.2-gcc-14.2.0/opt/sphenix/core/bin/python3

import argparse
import csv
import os
import sys


N_EBDC = 24
N_FEE_PER_EBDC = 26
N_FEE = N_EBDC * N_FEE_PER_EBDC

EXPECTED_IDENTITIES = {
    (f"ebdc{i:02d}", fee)
    for i in range(N_EBDC)
    for fee in range(N_FEE_PER_EBDC)
}


def check_run(run_dir):
    filename = os.path.join(run_dir, "tpc_historian.csv")
    problems = []

    if not os.path.isfile(filename):
        return None, [f"missing file: {filename}"]

    try:
        f = open(filename, "r", newline="")
    except OSError as exc:
        return None, [f"cannot open file: {exc}"]

    with f:
        reader = csv.DictReader(f)

        if reader.fieldnames is None:
            return None, ["missing CSV header"]

        required = {"timestamp", "hostname", "fee_id"}
        missing = required - set(reader.fieldnames)

        if missing:
            return None, [
                "missing required columns: " + ", ".join(sorted(missing))
            ]

        row_count = 0
        timestamp_count = 0
        previous_timestamp = None

        current_timestamp = None
        current_identities = set()
        current_rows = 0

        first_timestamp = None
        last_timestamp = None

        def finish_timestamp():
            nonlocal timestamp_count

            if current_timestamp is None:
                return

            timestamp_count += 1

            if current_rows != N_FEE:
                problems.append(
                    f"timestamp {current_timestamp}: "
                    f"{current_rows} rows instead of {N_FEE}"
                )

            if current_identities != EXPECTED_IDENTITIES:
                missing_ids = EXPECTED_IDENTITIES - current_identities
                extra_ids = current_identities - EXPECTED_IDENTITIES

                if missing_ids:
                    problems.append(
                        f"timestamp {current_timestamp}: "
                        f"{len(missing_ids)} expected FEE identities missing"
                    )

                if extra_ids:
                    problems.append(
                        f"timestamp {current_timestamp}: "
                        f"{len(extra_ids)} unexpected FEE identities"
                    )

        for line_number, row in enumerate(reader, start=2):
            row_count += 1

            try:
                timestamp = int(float(row["timestamp"]))
                fee_id = int(row["fee_id"])
                hostname = row["hostname"]
            except (ValueError, TypeError) as exc:
                problems.append(
                    f"line {line_number}: invalid identity/timestamp: {exc}"
                )
                continue

            identity = (hostname, fee_id)

            if first_timestamp is None:
                first_timestamp = timestamp

            last_timestamp = timestamp

            if current_timestamp is None:
                current_timestamp = timestamp

            elif timestamp != current_timestamp:
                finish_timestamp()

                if timestamp <= current_timestamp:
                    problems.append(
                        f"timestamp order error: "
                        f"{current_timestamp} followed by {timestamp}"
                    )

                elif timestamp - current_timestamp != 15:
                    problems.append(
                        f"timestamp spacing error: "
                        f"{current_timestamp} -> {timestamp} "
                        f"(dt={timestamp - current_timestamp})"
                    )

                previous_timestamp = current_timestamp
                current_timestamp = timestamp
                current_identities = set()
                current_rows = 0

            if identity in current_identities:
                problems.append(
                    f"timestamp {timestamp}: duplicate identity "
                    f"{hostname} fee {fee_id}"
                )

            current_identities.add(identity)
            current_rows += 1

        finish_timestamp()

    if row_count == 0:
        problems.append("no data rows")

    if row_count % N_FEE != 0:
        problems.append(
            f"total row count {row_count} is not divisible by {N_FEE}"
        )

    summary = {
        "rows": row_count,
        "timestamps": timestamp_count,
        "first_timestamp": first_timestamp,
        "last_timestamp": last_timestamp,
    }

    return summary, problems


def main():
    parser = argparse.ArgumentParser(
        description="Structural triage of TPC historian files."
    )
    parser.add_argument(
        "--processed-dir",
        default="processed",
        help="Directory containing run_*/tpc_historian.csv",
    )
    args = parser.parse_args()

    run_dirs = []

    for name in os.listdir(args.processed_dir):
        if not name.startswith("run_"):
            continue

        try:
            run_number = int(name[4:])
        except ValueError:
            continue

        path = os.path.join(args.processed_dir, name)

        if os.path.isdir(path):
            run_dirs.append((run_number, path))

    run_dirs.sort()

    total_runs = 0
    passed_runs = 0
    failed_runs = 0
    total_rows = 0
    total_timestamps = 0

    for run_number, run_dir in run_dirs:
        total_runs += 1

        summary, problems = check_run(run_dir)

        if summary is not None:
            total_rows += summary["rows"]
            total_timestamps += summary["timestamps"]

        if problems:
            failed_runs += 1
            print(f"\nRUN {run_number}: FAIL")

            for problem in problems:
                print(f"  {problem}")
        else:
            passed_runs += 1

    print()
    print("========================================")
    print("TPC HISTORIAN STRUCTURAL TRIAGE")
    print("========================================")
    print(f"Runs examined:       {total_runs}")
    print(f"Runs passed:         {passed_runs}")
    print(f"Runs with problems:  {failed_runs}")
    print(f"Total timestamps:    {total_timestamps}")
    print(f"Total rows:          {total_rows}")
    print("========================================")

    if failed_runs:
        sys.exit(1)


if __name__ == "__main__":
    main()
