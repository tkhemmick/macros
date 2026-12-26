#!/usr/bin/env python3

import json
from datetime import datetime
from zoneinfo import ZoneInfo


INPUT_FILE = "N.01.R1_V0Set_2025-07-10_2026-02-15.json"
OUTPUT_FILE = "tpc_standby_intervals.json"

MIN_STANDBY_MINUTES = 20.0
EXPECTED_STEP_SECONDS = 300.0

tz = ZoneInfo("America/New_York")


# ------------------------------------------------------------
# Standby definition.
#
# These four GEM setpoints are common to the standby
# configurations we examined.  Transfer voltages T1-T4 are
# deliberately NOT part of the standby definition.
# ------------------------------------------------------------

STANDBY_GEM_V0SET = {
    "N.01.R1.G1": 157.3,
    "N.01.R1.G2": 191.6,
    "N.01.R1.G3": 257.2,
    "N.01.R1.G4": 289.4,
}


# ------------------------------------------------------------
# Load historian.
# ------------------------------------------------------------

with open(INPUT_FILE) as f:
    data = json.load(f)

channels = data["channels"]


# ------------------------------------------------------------
# Convert each GEM history to timestamp -> value.
# ------------------------------------------------------------

gem_history = {}

for ch_name, target in STANDBY_GEM_V0SET.items():

    if ch_name not in channels:
        raise RuntimeError(
            f"Required channel {ch_name} is missing"
        )

    values = {}

    for timestamp, value in channels[ch_name]["values"]:
        timestamp = float(timestamp)
        value = float(value)

        if timestamp in values:
            raise RuntimeError(
                f"Duplicate timestamp for {ch_name}: "
                f"{timestamp}"
            )

        values[timestamp] = value

    gem_history[ch_name] = values


# ------------------------------------------------------------
# Require an identical timestamp grid for all four GEMs.
#
# Our acquisition showed 60,923 samples/channel.  Nevertheless,
# verify rather than assume.
# ------------------------------------------------------------

timestamp_sets = [
    set(values.keys())
    for values in gem_history.values()
]

timestamps = timestamp_sets[0]

for ch_name, values in gem_history.items():
    if set(values.keys()) != timestamps:
        raise RuntimeError(
            f"Timestamp grid differs for {ch_name}"
        )

timestamps = sorted(timestamps)


# ------------------------------------------------------------
# Mark each observation as matching the G1-G4 standby recipe.
#
# Exact equality is intentional here: V0Set is a programmed
# setpoint, not a noisy measured quantity.
# ------------------------------------------------------------

matches = []

for timestamp in timestamps:

    is_standby = all(
        gem_history[ch_name][timestamp] == target
        for ch_name, target in STANDBY_GEM_V0SET.items()
    )

    matches.append((timestamp, is_standby))


# ------------------------------------------------------------
# Build contiguous matching intervals.
#
# A missing 5-minute observation breaks an interval.  We do not
# bridge gaps or interpolate.
#
# Duration follows the convention used in our earlier G4 study:
# end_time - start_time.
# ------------------------------------------------------------

candidate_intervals = []

interval_start = None
previous_timestamp = None

for timestamp, is_standby in matches:

    contiguous = (
        previous_timestamp is not None
        and abs(
            timestamp
            - previous_timestamp
            - EXPECTED_STEP_SECONDS
        ) < 1.0
    )

    if is_standby:

        if interval_start is None:
            interval_start = timestamp

        elif not contiguous:
            candidate_intervals.append(
                (interval_start, previous_timestamp)
            )
            interval_start = timestamp

    else:

        if interval_start is not None:
            candidate_intervals.append(
                (interval_start, previous_timestamp)
            )
            interval_start = None

    previous_timestamp = timestamp


if interval_start is not None:
    candidate_intervals.append(
        (interval_start, previous_timestamp)
    )


# ------------------------------------------------------------
# Apply minimum duration.
# ------------------------------------------------------------

accepted = []

for start_time, end_time in candidate_intervals:

    duration_minutes = (
        end_time - start_time
    ) / 60.0

    if duration_minutes >= MIN_STANDBY_MINUTES:

        # For now choose the observed timestamp nearest the
        # geometric midpoint.  VMon certification may move the
        # eventual reference time inward if necessary.

        midpoint = 0.5 * (start_time + end_time)

        interval_timestamps = [
            t for t in timestamps
            if start_time <= t <= end_time
        ]

        reference_time = min(
            interval_timestamps,
            key=lambda t: abs(t - midpoint)
        )

        accepted.append({
            "index": len(accepted),
            "start_time": start_time,
            "end_time": end_time,
            "reference_time": reference_time,
            "duration_minutes": duration_minutes
        })


# ------------------------------------------------------------
# Write machine-readable interval table.
# ------------------------------------------------------------

output = {
    "source": INPUT_FILE,
    "criterion": {
        "G1_V0Set": 157.3,
        "G2_V0Set": 191.6,
        "G3_V0Set": 257.2,
        "G4_V0Set": 289.4,
        "minimum_duration_minutes": MIN_STANDBY_MINUTES
    },
    "intervals": accepted
}

with open(OUTPUT_FILE, "w") as f:
    json.dump(output, f, indent=2)


# ------------------------------------------------------------
# Human-readable summary.
# ------------------------------------------------------------

print()
print("TPC STANDBY INTERVAL BUILD")
print("--------------------------")
print("input samples:", len(timestamps))
print("raw G1-G4 matching intervals:", len(candidate_intervals))
print(
    f"accepted >= {MIN_STANDBY_MINUTES:.0f} min:",
    len(accepted)
)
print()
print("Wrote:", OUTPUT_FILE)

print()
print("FIRST 10 ACCEPTED INTERVALS")
print("---------------------------")

for interval in accepted[:10]:

    start_dt = datetime.fromtimestamp(
        interval["start_time"], tz
    )
    end_dt = datetime.fromtimestamp(
        interval["end_time"], tz
    )
    ref_dt = datetime.fromtimestamp(
        interval["reference_time"], tz
    )

    print(
        f'{interval["index"]:4d}  '
        f'{start_dt.isoformat()}  '
        f'{end_dt.isoformat()}  '
        f'{interval["duration_minutes"]:7.1f} min  '
        f'ref={ref_dt.isoformat()}'
    )
