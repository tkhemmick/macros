#!/usr/bin/env python3

import json
import os
import sys
import time
import urllib.parse
import urllib.request


PROMETHEUS = "http://promspx01.sdcc.bnl.local:9090/api/v1/query_range"

INTERVAL_FILE = "tpc_standby_intervals.json"
OUTPUT_DIR = "raw/standby"

STEP_SECONDS = 300

METRICS = {
    "VMon": "sphenix_tpc_hv_caen_VMon",
    "IMon": "sphenix_tpc_hv_caen_IMon",
}

# We want GEM channels only.  T1-T4 are deliberately excluded.
GEM_LAYER_REGEX = "G[1-4]"


def query_prometheus(metric, start_time, end_time):
    """
    Fetch one metric for all TPC G1-G4 channels over one candidate
    standby interval.

    Returns the complete Prometheus 'data' object without
    interpretation or normalization.
    """

    query = (
        f'{metric}'
        f'{{HV_Layer=~"{GEM_LAYER_REGEX}"}}'
    )

    params = {
        "query": query,
        "start": str(start_time),
        "end": str(end_time),
        "step": str(STEP_SECONDS),
    }

    url = PROMETHEUS + "?" + urllib.parse.urlencode(params)

    with urllib.request.urlopen(url, timeout=120) as response:
        payload = json.load(response)

    if payload.get("status") != "success":
        raise RuntimeError(
            f"Prometheus query failed for {metric}: {payload}"
        )

    data = payload.get("data")

    if not isinstance(data, dict):
        raise RuntimeError(
            f"Malformed Prometheus response for {metric}"
        )

    if data.get("resultType") != "matrix":
        raise RuntimeError(
            f"Unexpected resultType for {metric}: "
            f'{data.get("resultType")}'
        )

    return data


def validate_result(metric_name, data):
    """
    Minimal acquisition-level sanity checks only.

    We do NOT require every GEM to have data.  Missing observations
    are themselves potentially useful information and must not cause
    us to manufacture values.
    """

    result = data.get("result")

    if not isinstance(result, list):
        raise RuntimeError(
            f"{metric_name}: result is not a list"
        )

    seen = set()

    for series in result:
        labels = series.get("metric", {})
        values = series.get("values")

        if not isinstance(values, list):
            raise RuntimeError(
                f"{metric_name}: malformed values array"
            )

        ch_name = labels.get("ch_name")
        hv_layer = labels.get("HV_Layer")

        if ch_name is None:
            raise RuntimeError(
                f"{metric_name}: series has no ch_name"
            )

        if hv_layer not in ("G1", "G2", "G3", "G4"):
            raise RuntimeError(
                f"{metric_name}: unexpected HV_Layer "
                f"{hv_layer} for {ch_name}"
            )

        # Prometheus can split what we regard as a physical channel
        # into multiple series if some other metadata label changes.
        # Therefore do NOT reject repeated ch_name values here.
        #
        # We merely count the unique physical channel names for the
        # diagnostic summary.
        seen.add(ch_name)

    return len(result), len(seen)


def output_is_complete(filename, interval_index):
    """
    Decide whether an existing interval file is complete enough to
    skip on restart.
    """

    if not os.path.exists(filename):
        return False

    try:
        with open(filename) as f:
            data = json.load(f)

        if data.get("interval", {}).get("index") != interval_index:
            return False

        measurements = data.get("measurements", {})

        for metric_name in METRICS:
            metric_data = measurements.get(metric_name)

            if not isinstance(metric_data, dict):
                return False

            if metric_data.get("resultType") != "matrix":
                return False

            if not isinstance(metric_data.get("result"), list):
                return False

        return True

    except Exception:
        return False


def atomic_write_json(filename, payload):
    """
    Never leave a partially written file masquerading as completed
    acquisition.
    """

    tmp_filename = filename + ".tmp"

    with open(tmp_filename, "w") as f:
        json.dump(payload, f, indent=2)

    os.replace(tmp_filename, filename)


def main():

    with open(INTERVAL_FILE) as f:
        interval_data = json.load(f)

    intervals = interval_data.get("intervals")

    if not isinstance(intervals, list):
        raise RuntimeError(
            f"{INTERVAL_FILE} does not contain an intervals list"
        )

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("TPC STANDBY MEASUREMENT FETCH")
    print("-----------------------------")
    print("interval file :", INTERVAL_FILE)
    print("output dir    :", OUTPUT_DIR)
    print("intervals     :", len(intervals))
    print("step          :", STEP_SECONDS, "seconds")
    print()

    fetched = 0
    skipped = 0

    for number, interval in enumerate(intervals):

        index = interval["index"]
        start_time = float(interval["start_time"])
        end_time = float(interval["end_time"])

        filename = os.path.join(
            OUTPUT_DIR,
            f"standby_{index:04d}.json"
        )

        if output_is_complete(filename, index):
            skipped += 1
            print(
                f"[{number + 1:4d}/{len(intervals):4d}] "
                f"{index:04d} already complete -- skipping"
            )
            continue

        print(
            f"[{number + 1:4d}/{len(intervals):4d}] "
            f"{index:04d} "
            f"{start_time:.0f} -> {end_time:.0f}"
        )

        measurements = {}
        diagnostics = {}

        for metric_name, prometheus_metric in METRICS.items():

            print(f"       fetching {metric_name} ...", end="")
            sys.stdout.flush()

            data = query_prometheus(
                prometheus_metric,
                start_time,
                end_time
            )

            nseries, nchannels = validate_result(
                metric_name,
                data
            )

            measurements[metric_name] = data

            diagnostics[metric_name] = {
                "series": nseries,
                "unique_ch_names": nchannels,
            }

            print(
                f" {nseries} series, "
                f"{nchannels} unique channels"
            )

        payload = {
            "interval": interval,

            "acquisition": {
                "prometheus": PROMETHEUS,
                "step_seconds": STEP_SECONDS,
                "HV_Layer_selection": GEM_LAYER_REGEX,
                "metrics": METRICS,
            },

            "diagnostics": diagnostics,

            # These are the unmodified Prometheus data objects.
            "measurements": measurements,
        }

        atomic_write_json(filename, payload)

        fetched += 1

        # Be polite to Prometheus.  This isn't scientifically
        # significant and can be changed or removed if desired.
        time.sleep(0.1)

    print()
    print("FETCH COMPLETE")
    print("--------------")
    print("newly fetched :", fetched)
    print("already present:", skipped)
    print("total          :", fetched + skipped)


if __name__ == "__main__":
    main()
