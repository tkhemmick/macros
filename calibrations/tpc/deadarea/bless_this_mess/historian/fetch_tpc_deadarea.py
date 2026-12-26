#! /cvmfs/sphenix.sdcc.bnl.gov/alma9.2-gcc-14.2.0/opt/sphenix/core/bin/python3

import argparse
import json
import os
import sys
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import urlopen


PROMETHEUS_URL = "http://130.199.6.28:9090/api/v1/query_range"

# Production TPC EBDCs only: ebdc00 ... ebdc23.
HOST_REGEX = r"ebdc(0[0-9]|1[0-9]|2[0-3])"

METRICS = {
    "fee_rx_ready": "sphenix_pytpc_fee_rx_ready",
    "fee_elink": "sphenix_pytpc_fee_sampa_elink_count",
    "digital_current": "sphenix_pytpc_fee_digi_curr_status",
}


def parse_time(text):
    """
    Accept an ISO-8601 time with timezone information and return Unix time.
    Example:
        2025-12-25T06:43:00-05:00
    """
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Cannot parse time '{text}': {exc}"
        )

    if dt.tzinfo is None:
        raise argparse.ArgumentTypeError(
            f"Time '{text}' has no timezone. "
            "Please include one, e.g. -05:00 or -04:00."
        )

    return dt.timestamp()


def filename_time(unix_time):
    """Return a UTC-independent label suitable for filenames."""
    return datetime.fromtimestamp(unix_time).strftime("%Y%m%d_%H%M%S")


def fetch_metric(metric, start, end, step):
    """
    Query Prometheus and return the complete JSON response.

    Deliberately performs no interpretation of the returned data.
    """
    query = f'{metric}{{hostname=~"{HOST_REGEX}"}}'

    params = {
        "query": query,
        "start": start,
        "end": end,
        "step": step,
    }

    url = PROMETHEUS_URL + "?" + urlencode(params)

    print(f"Querying: {query}")

    with urlopen(url) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(
        description="Fetch raw TPC dead-area instrumentation histories."
    )

    parser.add_argument(
        "--start",
        required=True,
        type=parse_time,
        help="Start time in ISO-8601 format including timezone",
    )

    parser.add_argument(
        "--end",
        required=True,
        type=parse_time,
        help="End time in ISO-8601 format including timezone",
    )

    parser.add_argument(
        "--step",
        default="15s",
        help="Prometheus query step (default: 15s)",
    )

    parser.add_argument(
        "--output-dir",
        default="raw",
        help="Directory for raw Prometheus responses (default: raw)",
    )

    args = parser.parse_args()

    if args.end <= args.start:
        print("ERROR: end time must be later than start time", file=sys.stderr)
        return 1

    os.makedirs(args.output_dir, exist_ok=True)

    tag = (
        filename_time(args.start)
        + "_"
        + filename_time(args.end)
    )

    for short_name, metric in METRICS.items():

        data = fetch_metric(
            metric,
            args.start,
            args.end,
            args.step,
        )

        output = os.path.join(
            args.output_dir,
            f"{short_name}_{tag}.json",
        )

        with open(output, "w") as fout:
            json.dump(data, fout, indent=2)

        nseries = len(data.get("data", {}).get("result", []))

        print(f"  {nseries} series")
        print(f"  wrote {output}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
