import requests
from datetime import datetime
from zoneinfo import ZoneInfo

url = "http://promspx01.sdcc.bnl.local:9090/api/v1/query_range"

tz = ZoneInfo("America/New_York")

# Known standby interval
start = datetime(2025, 7, 10, 12, 0, 0, tzinfo=tz)
end   = datetime(2025, 7, 10, 13, 0, 0, tzinfo=tz)

query = 'sphenix_tpc_hv_caen_V0Set{GEM_Module="N.01.R1"}'

params = {
    "query": query,
    "start": start.timestamp(),
    "end": end.timestamp(),
    "step": "1m"
}

r = requests.get(url, params=params)

if r.status_code != 200:
    print("HTTP status:", r.status_code)
    print(r.text)
    raise SystemExit(1)

data = r.json()
result = data["data"]["result"]

print("Number of series:", len(result))
print()

for series in sorted(
    result,
    key=lambda s: s["metric"].get("ch_name", "")
):
    metric = series["metric"]
    values = series["values"]

    print(
        metric.get("ch_name"),
        metric.get("HV_Layer"),
        "samples =", len(values),
        "first =", values[0][1] if values else "NO DATA"
    )
