#!/usr/bin/env python3

import csv
import json
import math

PLATEAU_FILE = "tpc_gem_plateaus.csv"
PERIOD_FILE  = "tpc_beam_period_times.json"
OUTPUT_FILE  = "tpc_gem_purple_intervals.csv"

# ------------------------------------------------------------
# Tunable physics parameter.
#
# Fractional part <= threshold stays at the lower integer.
# Fractional part >  threshold moves conservatively upward.
#
# Thus, for threshold = 0.25:
#
#     1.25 -> 1
#     1.26 -> 2
#
# We will inspect the resulting purple histories before freezing
# this value.
# ------------------------------------------------------------

PURPLE_FRACTION_THRESHOLD = 0.25

# Beginning of the valid TPC conditions-history universe.
# We make no statement about detector state before this time.

HISTORIAN_BEGIN_TIME = 1752120000   # REPLACE with exact July 10 timestamp

PERIODS = ["AuAu", "pp", "OO"]


def purple_integer(x):
    """
    Convert an analog N_app plateau value into the conservative
    integer number used by the purple history.
    """

    # Small negative values are just the zero population.
    if x <= 0.0:
        return 0

    n = math.floor(x)
    fraction = x - n

    if fraction <= PURPLE_FRACTION_THRESHOLD:
        return n

    return n + 1


# ------------------------------------------------------------
# Read beam-period boundaries.
# ------------------------------------------------------------

with open(PERIOD_FILE) as f:
    period_data = json.load(f)


def get_period_bounds(period):
    """
    Accept the beam-period-times JSON we produced earlier.

    The expected structure is something like

      {
        "AuAu": {
          ...,
          "begin_time": 1747797925,
          "end_time":   1765201266
        },
        ...
      }

    Give a useful error if the actual key names differ.
    """

    info = period_data[period]

    begin_keys = [
        "begin_time",
        "begin",
        "first_time",
        "start_time",
    ]

    end_keys = [
        "end_time",
        "end",
        "last_time",
        "stop_time",
    ]

    begin = None
    end = None

    for key in begin_keys:
        if key in info:
            begin = int(info[key])
            break

    for key in end_keys:
        if key in info:
            end = int(info[key])
            break

    if begin is None or end is None:
        raise RuntimeError(
            f"Could not determine time boundaries for {period} "
            f"from {PERIOD_FILE}. Keys are: {list(info.keys())}"
        )

    return begin, end


# ------------------------------------------------------------
# Read blue plateau definitions.
# ------------------------------------------------------------

plateaus = {}

with open(PLATEAU_FILE, newline="") as f:
    reader = csv.DictReader(f)

    for row in reader:

        period = row["beam_period"]

        if period not in PERIODS:
            continue

        gem = row["ch_name"]

        p = {
            "begin": int(row["begin_time"]),
            "end": int(row["end_time"]),
            "napp": float(row["N_app_plateau"]),
            "blue_index": int(row["plateau_index"]),
        }

        plateaus.setdefault((period, gem), []).append(p)


for key in plateaus:
    plateaus[key].sort(key=lambda p: p["begin"])


# ------------------------------------------------------------
# Construct purple pieces.
#
# For each GEM:
#
#   period start -> first blue plateau:
#       use first purple value
#
#   blue plateau:
#       use its own purple value
#
#   gap between blue plateaus:
#       use max(left purple, right purple)
#
#   last blue plateau -> period end:
#       use last purple value
#
# Then adjacent equal-valued pieces are merged.
# ------------------------------------------------------------

all_intervals = []


def add_piece(pieces, begin, end, value, source):

    if end <= begin:
        return

    pieces.append({
        "begin": begin,
        "end": end,
        "value": value,
        "source": source,
    })


def merge_pieces(pieces):

    if not pieces:
        return []

    pieces.sort(key=lambda p: p["begin"])

    merged = [pieces[0].copy()]

    for p in pieces[1:]:

        last = merged[-1]

        if (
            p["value"] == last["value"]
            and p["begin"] <= last["end"]
        ):
            last["end"] = max(last["end"], p["end"])

            # Preserve the fact that more than one construction
            # rule contributed to this final interval.
            if p["source"] not in last["source"].split("+"):
                last["source"] += "+" + p["source"]

        else:
            merged.append(p.copy())

    return merged


for period in PERIODS:

    period_begin, period_end = get_period_bounds(period)

    # Purple may not make statements before the historian exists.
    period_begin = max(period_begin, HISTORIAN_BEGIN_TIME)
    
    gems = sorted(
        gem
        for p, gem in plateaus
        if p == period
    )

    for gem in gems:

        plist = plateaus[(period, gem)]

        if not plist:
            continue

        # Add the purple integer to each blue plateau.
        for p in plist:
            p["purple"] = purple_integer(p["napp"])

        pieces = []

        # ----------------------------------------------------
        # One-sided extrapolation to beginning of beam period.
        # ----------------------------------------------------

        add_piece(
            pieces,
            period_begin,
            plist[0]["begin"],
            plist[0]["purple"],
            "LEFT_EXTRAPOLATION",
        )

        # ----------------------------------------------------
        # Blue plateaus and conservative gaps.
        # ----------------------------------------------------

        for i, p in enumerate(plist):

            add_piece(
                pieces,
                p["begin"],
                p["end"],
                p["purple"],
                "BLUE_PLATEAU",
            )

            if i + 1 < len(plist):

                q = plist[i + 1]

                gap_value = max(
                    p["purple"],
                    q["purple"],
                )

                add_piece(
                    pieces,
                    p["end"],
                    q["begin"],
                    gap_value,
                    "CONSERVATIVE_GAP",
                )

        # ----------------------------------------------------
        # One-sided extrapolation to end of beam period.
        # ----------------------------------------------------

        add_piece(
            pieces,
            plist[-1]["end"],
            period_end,
            plist[-1]["purple"],
            "RIGHT_EXTRAPOLATION",
        )

        merged = merge_pieces(pieces)

        for i, p in enumerate(merged):

            all_intervals.append({
                "beam_period": period,
                "ch_name": gem,
                "purple_index": i,
                "begin_time": p["begin"],
                "end_time": p["end"],
                "N_purple": p["value"],
                "source": p["source"],
            })


# ------------------------------------------------------------
# Write the permanent derived product.
# ------------------------------------------------------------

fieldnames = [
    "beam_period",
    "ch_name",
    "purple_index",
    "begin_time",
    "end_time",
    "N_purple",
    "source",
]

with open(OUTPUT_FILE, "w", newline="") as f:

    writer = csv.DictWriter(
        f,
        fieldnames=fieldnames,
    )

    writer.writeheader()
    writer.writerows(all_intervals)


# ------------------------------------------------------------
# Summary useful for our first sanity check.
# ------------------------------------------------------------

print()
print("TPC GEM PURPLE INTERVAL BUILD COMPLETE")
print("--------------------------------------")
print(
    f"fraction threshold : "
    f"{PURPLE_FRACTION_THRESHOLD:.2f}"
)
print()

for period in PERIODS:

    rows = [
        r for r in all_intervals
        if r["beam_period"] == period
    ]

    gems = set(r["ch_name"] for r in rows)

    changing = 0

    for gem in gems:
        n = sum(
            1 for r in rows
            if r["ch_name"] == gem
        )

        if n > 1:
            changing += 1

    print(
        f"{period:<4} : "
        f"{len(gems):3d} GEMs, "
        f"{len(rows):4d} purple intervals, "
        f"{changing:3d} time-dependent GEMs"
    )

print()
print(f"Wrote: {OUTPUT_FILE}")
print()
