import requests
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

url = "http://promspx01.sdcc.bnl.local:9090/api/v1/query_range"

tz = ZoneInfo("America/New_York")

start = datetime(2025, 7, 10, 0, 0, 0, tzinfo=tz)
end   = datetime(2026, 2, 15, 23, 59, 59, tzinfo=tz)

query = 'sphenix_tpc_hv_caen_V0Set{ch_name="N.01.R1.G4"}'

all_values = []
chunk_start = start

while chunk_start < end:

    chunk_end = min(chunk_start + timedelta(days=30), end)

    print("Querying:",
          chunk_start.isoformat(),
          "to",
          chunk_end.isoformat())

    params = {
        "query": query,
        "start": chunk_start.timestamp(),
        "end": chunk_end.timestamp(),
        "step": "5m"
    }

    r = requests.get(url, params=params)

    if r.status_code != 200:
        print("HTTP status:", r.status_code)
        print(r.text)
        raise SystemExit(1)

    data = r.json()
    result = data["data"]["result"]

    if len(result) > 1:
        raise RuntimeError(
            f"Expected at most one series, got {len(result)}"
        )

    if result:
        all_values.extend(result[0]["values"])

    chunk_start = chunk_end


# ------------------------------------------------------------
# Remove duplicate timestamps at chunk boundaries.
# ------------------------------------------------------------

values_by_time = {}

for timestamp, value in all_values:
    values_by_time[float(timestamp)] = value

values = [
    [timestamp, values_by_time[timestamp]]
    for timestamp in sorted(values_by_time)
]


# ------------------------------------------------------------
# Save the raw reference-channel history.
# ------------------------------------------------------------

output = {
    "query": query,
    "start": start.isoformat(),
    "end": end.isoformat(),
    "step": "5m",
    "values": values
}

filename = "N.01.R1.G4_V0Set_2025-07-10_2026-02-15.json"

with open(filename, "w") as f:
    json.dump(output, f, indent=2)

print()
print("Wrote:", filename)
print("number of samples:", len(values))

distinct = sorted(set(float(v[1]) for v in values))
print("distinct values:", distinct)

print()
print("TRANSITIONS")
print("-----------")

previous = None

for timestamp, value in values:

    value = float(value)

    if value != previous:

        dt = datetime.fromtimestamp(
            float(timestamp), tz
        )

        print(dt.isoformat(), value)

        previous = value
