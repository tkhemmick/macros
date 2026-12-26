#!/usr/bin/env python3
"""Build per-FEE monitoring-state intervals for one sPHENIX physics run.

Usage:
    python3 build_fee_intervals.py 79513
    python3 build_fee_intervals.py 79513 --input-dir processed --output-dir fee_intervals

The sample at t describes [t, next_sample_t), except that intervals longer
than --max-gap are excluded from exposure and flagged as monitoring gaps.
No time is extrapolated before the first or after the last observation.
"""
import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path

STATES = ("LIVE", "SUSPECT", "UNKNOWN")


def numeric(value):
    if value is None or value.strip() == "":
        return None
    try:
        result = float(value)
    except ValueError:
        return None
    return result if math.isfinite(result) else None


def classify(row):
    rx = numeric(row["rx_ready"])
    elink = numeric(row["elink_enabled"])
    if rx == 0 or elink == 0:
        return "SUSPECT"
    if rx == 1 and elink is not None and elink > 0:
        return "LIVE"
    return "UNKNOWN"


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=int)
    parser.add_argument("--input-dir", default="processed")
    parser.add_argument("--output-dir", default="fee_intervals")
    parser.add_argument("--max-gap", type=int, default=45,
                        help="Maximum consecutive-sample separation to count as observed exposure (seconds)")
    args = parser.parse_args()
    if args.max_gap <= 0:
        parser.error("--max-gap must be positive")

    source = Path(args.input_dir) / f"run_{args.run}" / "tpc_historian.csv"
    if not source.is_file():
        parser.error(f"Input not found: {source}")

    samples = defaultdict(list)
    with source.open(newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"timestamp", "hostname", "fee_id", "rx_ready", "elink_enabled"}
        if not required.issubset(reader.fieldnames or []):
            parser.error(f"Missing columns: {sorted(required - set(reader.fieldnames or []))}")
        for row in reader:
            key = (row["hostname"], int(row["fee_id"]))
            samples[key].append((int(float(row["timestamp"])), classify(row)))

    interval_rows, summary_rows = [], []
    for (host, fee), records in sorted(samples.items()):
        records.sort()
        for a, b in zip(records, records[1:]):
            if a[0] == b[0]:
                raise ValueError(f"Duplicate timestamp for {host} FEE {fee}: {a[0]}")

        exposure = {state: 0 for state in STATES}
        gap_seconds = 0
        gap_count = 0
        changes = 0
        active = None
        fee_intervals = []

        def close_active():
            nonlocal active
            if active is not None:
                fee_intervals.append(active)
                active = None

        for i, (timestamp, state) in enumerate(records):
            if i and state != records[i - 1][1]:
                changes += 1
            if i + 1 == len(records):
                close_active()
                break
            next_time = records[i + 1][0]
            delta = next_time - timestamp
            if delta > args.max_gap:
                close_active()
                gap_seconds += delta
                gap_count += 1
                continue

            exposure[state] += delta
            if active is not None and active["state"] == state and active["end_time"] == timestamp:
                active["end_time"] = next_time
                active["n_sample_spans"] += 1
            else:
                close_active()
                active = dict(run=args.run, hostname=host, fee_id=fee,
                              state=state, begin_time=timestamp, end_time=next_time,
                              n_sample_spans=1)
        close_active()
        for interval in fee_intervals:
            interval["duration_s"] = interval["end_time"] - interval["begin_time"]
            interval_rows.append(interval)

        observed = sum(exposure.values())
        summary_rows.append(dict(
            run=args.run, hostname=host, fee_id=fee,
            first_sample=records[0][0], last_sample=records[-1][0],
            n_samples=len(records), n_state_changes=changes,
            live_s=exposure["LIVE"], suspect_s=exposure["SUSPECT"],
            unknown_s=exposure["UNKNOWN"], observed_s=observed,
            gap_s=gap_seconds, n_gaps=gap_count,
            live_fraction=(f"{exposure['LIVE'] / observed:.8f}" if observed else ""),
            ever_suspect=int(any(state == "SUSPECT" for _, state in records)),
        ))

    out = Path(args.output_dir) / f"run_{args.run}"
    write_csv(out / "fee_intervals.csv",
              ["run", "hostname", "fee_id", "state", "begin_time", "end_time",
               "duration_s", "n_sample_spans"], interval_rows)
    write_csv(out / "fee_run_summary.csv",
              ["run", "hostname", "fee_id", "first_sample", "last_sample",
               "n_samples", "n_state_changes", "live_s", "suspect_s", "unknown_s",
               "observed_s", "gap_s", "n_gaps", "live_fraction", "ever_suspect"],
              summary_rows)
    print(f"Run {args.run}: {len(samples)} FEEs, {len(interval_rows)} intervals")
    print(f"Wrote {out / 'fee_intervals.csv'}")
    print(f"Wrote {out / 'fee_run_summary.csv'}")
    if len(samples) != 624:
        print(f"WARNING: expected 624 FEEs, found {len(samples)}")


if __name__ == "__main__":
    main()
