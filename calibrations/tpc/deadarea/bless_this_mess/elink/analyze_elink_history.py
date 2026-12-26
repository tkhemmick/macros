#!/usr/bin/env python3

import csv
import math
import os
import sys
from collections import Counter, defaultdict

INPUT_DIR = "processed"
OUTPUT_DIR = "elink_analysis"
HISTORIAN_NAME = "tpc_historian.csv"

IMPORTANT_VALUES = [0, 24, 26, 27, 28, 31, 32]


def finite_int(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(v):
        return None
    return int(v)


def find_runs():
    runs = []

    for name in os.listdir(INPUT_DIR):
        if not name.startswith("run_"):
            continue

        try:
            run = int(name[4:])
        except ValueError:
            continue

        path = os.path.join(INPUT_DIR, name, HISTORIAN_NAME)

        if os.path.isfile(path):
            runs.append((run, path))

    runs.sort()
    return runs


def mode_from_counter(c):
    if not c:
        return None

    # Deterministic tie-break: choose larger enabled count.
    return max(c.items(), key=lambda x: (x[1], x[0]))[0]


def main():

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    run_files = find_runs()

    if not run_files:
        raise RuntimeError(
            f"No {INPUT_DIR}/run_*/{HISTORIAN_NAME} files found"
        )

    print(f"Found {len(run_files)} runs", file=sys.stderr, flush=True)

    # Season-wide information for each physical FEE.
    fee_hist = defaultdict(Counter)
    fee_nan = Counter()
    fee_total = Counter()

    # First/last occurrence of each finite enabled value.
    fee_first = {}
    fee_last = {}

    # Global within-run transition counts.
    transition_counts = Counter()

    run_output = os.path.join(
        OUTPUT_DIR, "elink_run_history.csv"
    )
    transition_output = os.path.join(
        OUTPUT_DIR, "elink_transitions.csv"
    )
    fee_output = os.path.join(
        OUTPUT_DIR, "elink_fee_summary.csv"
    )

    with open(run_output, "w", newline="") as frun, \
         open(transition_output, "w", newline="") as ftrans:

        run_writer = csv.writer(frun)
        trans_writer = csv.writer(ftrans)

        run_header = [
            "run", "hostname", "fee_id",
            "samples", "finite", "nan",
            "min", "max", "mode"
        ]

        run_header += [
            f"count_{v}" for v in IMPORTANT_VALUES
        ]

        run_header += ["count_other"]

        run_writer.writerow(run_header)

        trans_writer.writerow([
            "run",
            "hostname",
            "fee_id",
            "from_value",
            "to_value",
            "from_timestamp",
            "to_timestamp"
        ])

        nruns = len(run_files)

        for irun, (run, path) in enumerate(run_files, 1):

            # Everything below is reset at each run boundary.
            run_hist = defaultdict(Counter)
            run_nan = Counter()
            run_total = Counter()

            last_value = {}
            last_timestamp = {}

            with open(path, newline="") as f:

                reader = csv.DictReader(f)

                required = {
                    "timestamp",
                    "hostname",
                    "fee_id",
                    "elink_enabled"
                }

                missing = required - set(reader.fieldnames or [])

                if missing:
                    raise RuntimeError(
                        f"{path}: missing columns {sorted(missing)}"
                    )

                for row in reader:

                    host = row["hostname"]
                    fee = int(row["fee_id"])
                    key = (host, fee)
                    timestamp = row["timestamp"]

                    value = finite_int(row["elink_enabled"])

                    fee_total[key] += 1
                    run_total[key] += 1

                    if value is None:

                        fee_nan[key] += 1
                        run_nan[key] += 1

                        # NaN means no observation.
                        # It does NOT generate a state transition.
                        continue

                    fee_hist[key][value] += 1
                    run_hist[key][value] += 1

                    fvkey = (host, fee, value)

                    if fvkey not in fee_first:
                        fee_first[fvkey] = (run, timestamp)

                    fee_last[fvkey] = (run, timestamp)

                    # Only finite observations participate in transitions.
                    # last_value is reset at every run boundary.
                    if key in last_value and value != last_value[key]:

                        old = last_value[key]

                        trans_writer.writerow([
                            run,
                            host,
                            fee,
                            old,
                            value,
                            last_timestamp[key],
                            timestamp
                        ])

                        transition_counts[(old, value)] += 1

                    last_value[key] = value
                    last_timestamp[key] = timestamp

            # Write one summary row per FEE for this run.
            for key in sorted(run_total):

                host, fee = key
                hist = run_hist[key]

                finite = sum(hist.values())
                samples = run_total[key]
                n_nan = run_nan[key]

                if finite:
                    vmin = min(hist)
                    vmax = max(hist)
                    mode = mode_from_counter(hist)
                else:
                    vmin = ""
                    vmax = ""
                    mode = ""

                important_count = sum(
                    hist.get(v, 0)
                    for v in IMPORTANT_VALUES
                )

                other = finite - important_count

                out = [
                    run,
                    host,
                    fee,
                    samples,
                    finite,
                    n_nan,
                    vmin,
                    vmax,
                    mode
                ]

                out += [
                    hist.get(v, 0)
                    for v in IMPORTANT_VALUES
                ]

                out += [other]

                run_writer.writerow(out)

            if irun % 100 == 0 or irun == nruns:
                print(
                    f"Processed {irun}/{nruns} runs",
                    file=sys.stderr,
                    flush=True
                )

    # Discover every enabled value that actually occurred.
    all_values = sorted({
        value
        for hist in fee_hist.values()
        for value in hist
    })

    # One row per physical FEE for the entire season.
    with open(fee_output, "w", newline="") as f:

        writer = csv.writer(f)

        header = [
            "hostname",
            "fee_id",
            "samples",
            "finite",
            "nan",
            "min",
            "max",
            "mode"
        ]

        for v in all_values:
            header += [
                f"count_{v}",
                f"first_run_{v}",
                f"first_time_{v}",
                f"last_run_{v}",
                f"last_time_{v}"
            ]

        writer.writerow(header)

        for key in sorted(fee_total):

            host, fee = key
            hist = fee_hist[key]
            finite = sum(hist.values())

            out = [
                host,
                fee,
                fee_total[key],
                finite,
                fee_nan[key],
                min(hist) if hist else "",
                max(hist) if hist else "",
                mode_from_counter(hist) if hist else ""
            ]

            for v in all_values:

                fvkey = (host, fee, v)

                if fvkey in fee_first:
                    first_run, first_time = fee_first[fvkey]
                    last_run, last_time = fee_last[fvkey]
                else:
                    first_run = ""
                    first_time = ""
                    last_run = ""
                    last_time = ""

                out += [
                    hist.get(v, 0),
                    first_run,
                    first_time,
                    last_run,
                    last_time
                ]

            writer.writerow(out)

    print("\nWITHIN-RUN TRANSITION MATRIX", file=sys.stderr)

    for (old, new), count in sorted(
        transition_counts.items(),
        key=lambda x: (-x[1], x[0])
    ):
        print(
            f"{old:2d} -> {new:2d} : {count}",
            file=sys.stderr
        )

    print("\nWrote:", file=sys.stderr)
    print(f"  {fee_output}", file=sys.stderr)
    print(f"  {run_output}", file=sys.stderr)
    print(f"  {transition_output}", file=sys.stderr)


if __name__ == "__main__":
    main()
