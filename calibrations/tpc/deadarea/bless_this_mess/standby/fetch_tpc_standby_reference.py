#!/usr/bin/env python3

import requests
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

url = "http://promspx01.sdcc.bnl.local:9090/api/v1/query_range"

tz = ZoneInfo("America/New_York")

start = datetime(2025, 7, 10, 0, 0, 0, tzinfo=tz)
end   = datetime(2026, 2, 15, 23, 59, 59, tzinfo=tz)

query = 'sphenix_tpc_hv_caen_V0Set{GEM_Module="N.01.R1"}'

STEP = "5m"
CHUNK_DAYS = 30

# History indexed by ch_name.
#
# Each entry contains:
#   metric : exact Prometheus labels
#   values : list of [timestamp, value]
#
histories = {}

chunk_start = start

while chunk_start < end:

    chunk_end = min(
        chunk_start + timedelta(days=CHUNK_DAYS),
        end
    )

    print(
        "Querying:",
        chunk_start.isoformat(),
        "to",
        chunk_end.isoformat(),
        flush=True
    )

    params = {
        "query": query,
        "start": chunk_start.timestamp(),
        "end": chunk_end.timestamp(),
        "step": STEP
    }

    r = requests.get(url, params=params)

    if r.status_code != 200:
        print("HTTP status:", r.status_code)
        print(r.text)
        raise SystemExit(1)

    data = r.json()
    result = data["data"]["result"]

    print(
        "  returned series:",
        len(result),
        flush=True
    )

    for series in result:

        metric = series["metric"]
        ch_name = metric.get("ch_name")

        if not ch_name:
            raise RuntimeError(
                "Returned series has no ch_name label"
            )

        if ch_name not in histories:
            histories[ch_name] = {
                "metric": metric,
                "values": []
            }
        else:
            # A label change would cause Prometheus to return a
            # distinct series.  Do not silently merge such a change.
            if histories[ch_name]["metric"] != metric:
                raise RuntimeError(
                    f"Metadata changed for {ch_name}"
                )

        histories[ch_name]["values"].extend(
            series["values"]
        )

    chunk_start = chunk_end


# ------------------------------------------------------------
# Remove duplicate timestamps caused by chunk boundaries.
#
# If the same timestamp occurs twice with different values,
# abort rather than silently choosing one.
# ------------------------------------------------------------

for ch_name, history in histories.items():

    values_by_time = {}

    for timestamp, value in history["values"]:

        timestamp = float(timestamp)

        if timestamp in values_by_time:
            if values_by_time[timestamp] != value:
                raise RuntimeError(
                    f"Conflicting duplicate for {ch_name} "
                    f"at timestamp {timestamp}: "
                    f"{values_by_time[timestamp]} vs {value}"
                )

        values_by_time[timestamp] = value

    history["values"] = [
        [timestamp, values_by_time[timestamp]]
        for timestamp in sorted(values_by_time)
    ]


# ------------------------------------------------------------
# Basic structural report.
#
# This is NOT standby classification.  It merely tells us what
# the acquisition actually returned.
# ------------------------------------------------------------

print()
print("CHANNEL SUMMARY")
print("---------------")

for ch_name in sorted(histories):

    history = histories[ch_name]
    values = history["values"]

    distinct = sorted(
        set(float(v[1]) for v in values)
    )

    print(
        ch_name,
        "samples =", len(values),
        "distinct values =", len(distinct)
    )


# ------------------------------------------------------------
# Save the raw eight-channel reference history.
# ------------------------------------------------------------

output = {
    "query": query,
    "start": start.isoformat(),
    "end": end.isoformat(),
    "step": STEP,
    "channels": {
        ch_name: histories[ch_name]
        for ch_name in sorted(histories)
    }
}

filename = (
    "N.01.R1_V0Set_"
    "2025-07-10_2026-02-15.json"
)

with open(filename, "w") as f:
    json.dump(output, f, indent=2)

print()
print("Wrote:", filename)
print("number of channels:", len(histories))
