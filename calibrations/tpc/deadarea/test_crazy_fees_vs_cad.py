#!/usr/bin/env python3

import csv
from datetime import datetime, timezone

from sqlalchemy import create_engine, text


CAD_FILE = "cad_lumi_counting_clean.csv"

DB_URL = "postgresql://phnxrc@sphnxdaqdbreplica.sdcc.bnl.gov/daq"


# The five substantial crazy episodes plus the small later
# ebdc05 fee03 episode.
EPISODES = [
    ("ebdc17", 11, 71771, 71778),
    ("ebdc05",  3, 71955, 71958),
    ("ebdc13", 16, 74116, 74118),
    ("ebdc04", 17, 76779, 76786),
    ("ebdc17", 23, 81581, 81586),

    # Small later episode, kept separate deliberately.
    ("ebdc05",  3, 79614, 79614),
]


def utc(t):
    return datetime.fromtimestamp(
        t, tz=timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S")


# ----------------------------------------------------------------------
# Read the cleaned CAD START/STOP history.
# ----------------------------------------------------------------------

cad_events = []

with open(CAD_FILE, newline="") as f:

    reader = csv.DictReader(f)

    for row in reader:
        cad_events.append(
            (int(row["timestamp"]), row["event"].strip())
        )


cad_events.sort()


# We have already established that this file is:
#
#     START STOP START STOP ...
#
# with 615 STARTs and 615 STOPs.
#
# Nevertheless, verify that assumption here rather than silently
# depending upon it.
# ----------------------------------------------------------------------

if len(cad_events) % 2 != 0:
    raise RuntimeError("CAD event count is not even")


stores = []

for i in range(0, len(cad_events), 2):

    start_time, start_type = cad_events[i]
    stop_time, stop_type = cad_events[i + 1]

    if start_type != "START" or stop_type != "STOP":
        raise RuntimeError(
            f"CAD sequence failure at entries {i}, {i+1}: "
            f"{start_type}, {stop_type}"
        )

    stores.append({
        "store": i // 2,
        "start": start_time,
        "stop": stop_time,
    })


# ----------------------------------------------------------------------
# Collect the run numbers we actually need.
# ----------------------------------------------------------------------

requested_runs = []

for hostname, fee_id, first_run, last_run in EPISODES:
    requested_runs.extend(range(first_run, last_run + 1))

requested_runs = sorted(set(requested_runs))


# ----------------------------------------------------------------------
# Get DAQ begin/end timestamps.
# ----------------------------------------------------------------------

engine = create_engine(DB_URL)

sql = text("""
    SELECT
        runnumber,
        extract(
            epoch from brtimestamp AT TIME ZONE 'America/New_York'
        ) AS begin_run,
        extract(
            epoch from ertimestamp AT TIME ZONE 'America/New_York'
        ) AS end_run
    FROM run
    WHERE runnumber = ANY(:runs)
    ORDER BY runnumber
""")


with engine.connect() as conn:

    rows = conn.execute(
        sql,
        {"runs": requested_runs}
    ).fetchall()


run_times = {}

for row in rows:

    runnumber = int(row.runnumber)

    if row.begin_run is None or row.end_run is None:
        continue

    run_times[runnumber] = (
        int(row.begin_run),
        int(row.end_run)
    )


# ----------------------------------------------------------------------
# Determine which CAD interval contains a run.
#
# We use the run midpoint for the primary assignment.
#
# Also report whether the entire run lies inside that CAD interval.
# ----------------------------------------------------------------------

def find_store(run_begin, run_end):

    midpoint = (run_begin + run_end) // 2

    for store in stores:

        if store["start"] <= midpoint < store["stop"]:

            fully_inside = (
                store["start"] <= run_begin
                and run_end <= store["stop"]
            )

            return store, fully_inside

    return None, False


# ----------------------------------------------------------------------
# Report.
# ----------------------------------------------------------------------

print()
print("CRAZY FEE vs CAD STORE TEST")
print("===========================")
print()
print("CAD START/STOP intervals:", len(stores))
print()


for hostname, fee_id, first_run, last_run in EPISODES:

    print()
    print("------------------------------------------------------------")
    print(
        f"{hostname} fee{fee_id:02d}   "
        f"runs {first_run}-{last_run}"
    )
    print("------------------------------------------------------------")

    store_numbers = set()

    missing_runs = []

    for run in range(first_run, last_run + 1):

        if run not in run_times:
            missing_runs.append(run)
            print(f"run {run}: NO DAQ TIMESTAMPS")
            continue

        run_begin, run_end = run_times[run]

        store, fully_inside = find_store(run_begin, run_end)

        if store is None:

            print(
                f"run {run}: "
                f"{utc(run_begin)} -> {utc(run_end)}   "
                f"NO CAD INTERVAL"
            )

            continue

        store_numbers.add(store["store"])

        inside_text = (
            "FULLY INSIDE"
            if fully_inside
            else "CROSSES CAD EDGE"
        )

        print(
            f"run {run}: "
            f"{utc(run_begin)} -> {utc(run_end)}   "
            f"CAD {store['store']:3d}   "
            f"{inside_text}"
        )


    print()

    if missing_runs:
        print("Missing DAQ runs:", missing_runs)

    if len(store_numbers) == 1:

        store_number = next(iter(store_numbers))
        store = stores[store_number]

        print("*** ONE CAD INTERVAL ***")
        print("CAD interval :", store_number)
        print(
            "CAD START    :",
            store["start"],
            utc(store["start"])
        )
        print(
            "CAD STOP     :",
            store["stop"],
            utc(store["stop"])
        )

    elif len(store_numbers) == 0:

        print("*** NO CAD INTERVAL ASSIGNMENT ***")

    else:

        print(
            "*** MULTIPLE CAD INTERVALS:",
            sorted(store_numbers),
            "***"
        )


print()
print("TEST COMPLETE")
