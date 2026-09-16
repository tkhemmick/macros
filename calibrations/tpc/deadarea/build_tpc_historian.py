#! /cvmfs/sphenix.sdcc.bnl.gov/alma9.2-gcc-14.2.0/opt/sphenix/core/bin/python3

import argparse
import csv
import json
import math
import os
import re
import sys
from collections import defaultdict


HOSTS = [f"ebdc{i:02d}" for i in range(24)]
FEES = list(range(26))


def load_json(filename):
    print(f"Reading {filename}")
    with open(filename) as fin:
        data = json.load(fin)

    if data.get("status") != "success":
        raise RuntimeError(f"Prometheus query failed in {filename}")

    result = data.get("data", {}).get("result", [])
    print(f"  {len(result)} Prometheus series")
    return result


def fee_number(metric):
    """
    Return integer fee_id.

    Prometheus labels are strings, but physical FEE identity is
    (hostname, fee_id).
    """
    value = metric.get("fee_id")
    if value is None:
        return None

    try:
        return int(value)
    except ValueError:
        return None


def valid_identity(hostname, fee):
    if hostname not in HOSTS:
        return False
    if fee not in FEES:
        return False
    return True

def store_observation(values, key, value, description):
    """
    Store one normalized Prometheus observation without ever silently
    overwriting conflicting data.

    Returns True for an identical duplicate, False for a new observation.
    A conflicting duplicate is an integrity error.
    """
    if key not in values:
        values[key] = value
        return False

    old_value = values[key]

    if old_value == value:
        return True

    raise RuntimeError(
        "\nConflicting Prometheus observations detected:\n"
        f"  quantity: {description}\n"
        f"  key:      {key}\n"
        f"  existing: {old_value}\n"
        f"  new:      {value}"
    )


def collect_rx(series):
    """
    Return:
        values[(timestamp, hostname, fee)] = value
        timestamps = set of timestamps
    """
    values = {}
    timestamps = set()
    duplicate_count = 0
    for item in series:
        metric = item.get("metric", {})
        hostname = metric.get("hostname")
        fee = fee_number(metric)

        if not valid_identity(hostname, fee):
            continue

        for timestamp, value in item.get("values", []):
            timestamp = int(float(timestamp))
            timestamps.add(timestamp)
            if store_observation(
                    values,
                    (timestamp, hostname, fee),
                    float(value),
                    "rx_ready",
            ):
                duplicate_count += 1
            #values[(timestamp, hostname, fee)] = float(value)
    print(f"  RX identical duplicate observations: {duplicate_count}")
    return values, timestamps


def safe_column_name(text):
    """
    Convert a Prometheus status label into a readable CSV column name.

    The original literal status strings are still printed when discovered.
    """
    name = text.strip().lower()
    name = re.sub(r"[^a-z0-9]+", "_", name)
    name = name.strip("_")
    return name


def collect_status_metric(series, prefix):
    """
    Collect a Prometheus metric whose individual series are distinguished
    by the label 'status'.

    Return:
        values[(timestamp, hostname, fee, status)] = value
        timestamps = set of timestamps
        statuses = set of literal Prometheus status labels
    """
    values = {}
    timestamps = set()
    statuses = set()
    duplicate_count = 0
    
    for item in series:
        metric = item.get("metric", {})
        hostname = metric.get("hostname")
        fee = fee_number(metric)
        status = metric.get("status")

        if not valid_identity(hostname, fee):
            continue

        if status is None:
            continue

        statuses.add(status)

        for timestamp, value in item.get("values", []):
            timestamp = int(float(timestamp))
            timestamps.add(timestamp)
            if store_observation(
                    values,
                    (timestamp, hostname, fee, status),
                    float(value),
                    prefix,
            ):
                duplicate_count += 1
            #values[(timestamp, hostname, fee, status)] = float(value)

    print(f"\n{prefix} status labels:")
    for status in sorted(statuses):
        print(f"  {status!r}")
    print(
        f"  {prefix} identical duplicate observations: "
        f"{duplicate_count}"
    )
    return values, timestamps, statuses


def write_value(row, value):
    if value is None:
        row.append("NaN")
    elif math.isnan(value):
        row.append("NaN")
    else:
        row.append(value)


def main():

    parser = argparse.ArgumentParser(
        description="Build normalized TPC instrumentation historian."
    )

    parser.add_argument("rx_file")
    parser.add_argument("elink_file")
    parser.add_argument("digital_current_file")

    parser.add_argument(
        "--output-dir",
        default="processed",
        help="Output directory (default: processed)",
    )

    parser.add_argument(
        "--output",
        default=None,
        help="Explicit output CSV filename",
    )

    args = parser.parse_args()

    rx_series = load_json(args.rx_file)
    elink_series = load_json(args.elink_file)
    dc_series = load_json(args.digital_current_file)

    rx, rx_times = collect_rx(rx_series)

    elink, elink_times, elink_statuses = collect_status_metric(
        elink_series, "E-link"
    )

    dc, dc_times, dc_statuses = collect_status_metric(
        dc_series, "Digital Current"
    )

    #
    # Use the union of every timestamp actually observed by Prometheus.
    # No health interpretation occurs here.
    #
    timestamps = sorted(rx_times | elink_times | dc_times)

    print()
    print(f"Unique timestamps: {len(timestamps)}")

    if timestamps:
        print(f"First timestamp:  {timestamps[0]}")
        print(f"Last timestamp:   {timestamps[-1]}")

    print(f"Physical FEEs:    {len(HOSTS) * len(FEES)}")
    print(f"Historian rows:   {len(timestamps) * len(HOSTS) * len(FEES)}")

    #
    # Preserve literal status names internally, but generate convenient
    # deterministic column names for the CSV.
    #
    elink_columns = {
        status: "elink_" + safe_column_name(status)
        for status in sorted(elink_statuses)
    }

    dc_columns = {
        status: "dc_" + safe_column_name(status)
        for status in sorted(dc_statuses)
    }

    #
    # Protect against two different literal status labels accidentally
    # collapsing onto the same sanitized CSV name.
    #
    all_column_names = (
        list(elink_columns.values()) +
        list(dc_columns.values())
    )

    if len(all_column_names) != len(set(all_column_names)):
        raise RuntimeError(
            "Two Prometheus status labels map to the same CSV column name."
        )

    os.makedirs(args.output_dir, exist_ok=True)

    if args.output is None:
        #
        # Derive the time tag from the RX filename.
        #
        basename = os.path.basename(args.rx_file)
        basename = re.sub(r"^fee_rx_ready_", "", basename)
        basename = re.sub(r"\.json$", "", basename)

        output = os.path.join(
            args.output_dir,
            f"tpc_historian_{basename}.csv",
        )
    else:
        output = args.output

    header = [
        "timestamp",
        "hostname",
        "fee_id",
        "rx_ready",
    ]

    for status in sorted(elink_statuses):
        header.append(elink_columns[status])

    for status in sorted(dc_statuses):
        header.append(dc_columns[status])

    print(f"\nWriting {output}")

    with open(output, "w", newline="") as fout:

        writer = csv.writer(fout)
        writer.writerow(header)

        for timestamp in timestamps:
            for hostname in HOSTS:
                for fee in FEES:

                    row = [
                        timestamp,
                        hostname,
                        fee,
                    ]

                    write_value(
                        row,
                        rx.get((timestamp, hostname, fee))
                    )

                    for status in sorted(elink_statuses):
                        write_value(
                            row,
                            elink.get(
                                (timestamp, hostname, fee, status)
                            )
                        )

                    for status in sorted(dc_statuses):
                        write_value(
                            row,
                            dc.get(
                                (timestamp, hostname, fee, status)
                            )
                        )

                    writer.writerow(row)

    print("Done.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
