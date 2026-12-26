#!/usr/bin/env python3

import csv
import glob
import math
import os
from collections import defaultdict, Counter
from datetime import datetime, timezone

from sqlalchemy import create_engine, text


CAD_FILE = "cad_lumi_counting_clean.csv"
PROCESSED_GLOB = "processed/run_*/electronics_history.csv"

OUTPUT_FILE = "elink_store_instability.csv"

DB_URL = "postgresql://phnxrc@sphnxdaqdbreplica.sdcc.bnl.gov/daq"

SAMPLE_SECONDS = 15


def utc(t):
    return datetime.fromtimestamp(
        t, tz=timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S")


def read_value(s):
    try:
        x = float(s)
    except (ValueError, TypeError):
        return None

    if math.isnan(x):
        return None

    return int(round(x))


# ----------------------------------------------------------------------
# Read cleaned CAD START/STOP intervals.
# ----------------------------------------------------------------------

cad_events = []

with open(CAD_FILE, newline="") as f:

    reader = csv.DictReader(f)

    for row in reader:
        cad_events.append(
            (int(row["timestamp"]), row["event"].strip())
        )

cad_events.sort()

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


print("CAD intervals:", len(stores))


# ----------------------------------------------------------------------
# Get the list of historian runs.
# ----------------------------------------------------------------------

files = sorted(glob.glob(PROCESSED_GLOB))

runs = []

run_to_file = {}

for filename in files:

    dirname = os.path.basename(os.path.dirname(filename))

    if not dirname.startswith("run_"):
        continue

    run = int(dirname[4:])

    runs.append(run)
    run_to_file[run] = filename

runs = sorted(set(runs))

print("Historian runs:", len(runs))


# ----------------------------------------------------------------------
# Read DAQ begin/end timestamps for all historian runs.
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
        {"runs": runs}
    ).fetchall()


run_times = {}

for row in rows:

    if row.begin_run is None or row.end_run is None:
        continue

    run_times[int(row.runnumber)] = (
        int(row.begin_run),
        int(row.end_run)
    )


# ----------------------------------------------------------------------
# Assign each run to a CAD interval using its midpoint.
#
# This is only used to determine which store's FEE history the run
# contributes to.
# ----------------------------------------------------------------------

def find_store(run_begin, run_end):

    midpoint = (run_begin + run_end) // 2

    for store in stores:

        if store["start"] <= midpoint < store["stop"]:
            return store["store"]

    return None


run_to_store = {}

for run in runs:

    if run not in run_times:
        continue

    begin, end = run_times[run]

    store = find_store(begin, end)

    if store is not None:
        run_to_store[run] = store


print("Runs assigned to CAD intervals:", len(run_to_store))

import csv

with open("run_to_store.csv", "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["run", "store"])
    for run, store in sorted(run_to_store.items()):
        writer.writerow([run, store])

print("Wrote run_to_store.csv")

# ----------------------------------------------------------------------
# Accumulate store/FEE observations.
#
# We preserve:
#
#   - every compact state
#   - sample exposure
#   - runs involved
#   - intermediate-state values
#   - direct intermediate -> different-intermediate transitions
#
# IMPORTANT:
#
# Transitions are counted only within a run.  We do NOT invent a
# transition between the last observation of one run and the first
# observation of another run.
# ----------------------------------------------------------------------

data = {}


def get_entry(store_number, hostname, fee_id):

    key = (store_number, hostname, fee_id)

    if key not in data:

        data[key] = {
            "runs": set(),

            "state_samples": Counter(),

            "intermediate_samples": 0,

            "intermediate_states": set(),

            "mid_to_mid_transitions": 0,

            "transition_breakdown": Counter(),

            "intermediate_compact_states": 0,

            "one_sample_intermediate_states": 0,
        }

    return data[key]


for ifile, filename in enumerate(files, 1):

    dirname = os.path.basename(os.path.dirname(filename))
    run = int(dirname[4:])

    if run not in run_to_store:
        continue

    store_number = run_to_store[run]

    # Histories within this run, used to count actual transitions.
    histories = defaultdict(list)

    with open(filename, newline="") as f:

        reader = csv.DictReader(f)

        for row in reader:

            hostname = row["hostname"].strip()
            fee_id = int(row["fee_id"])

            begin_time = int(row["begin_time"])
            end_time = int(row["end_time"])

            rx = read_value(row["rx_ready"])
            elink = read_value(row["elink_enabled"])

            n_samples = int(row["n_samples"])

            entry = get_entry(
                store_number,
                hostname,
                fee_id
            )

            entry["runs"].add(run)

            if elink is None:
                state_name = "NaN"
            else:
                state_name = str(elink)

            entry["state_samples"][state_name] += n_samples

            if elink is not None and 0 < elink < 32:

                entry["intermediate_samples"] += n_samples
                entry["intermediate_states"].add(elink)

                entry["intermediate_compact_states"] += 1

                if n_samples == 1:
                    entry["one_sample_intermediate_states"] += 1

            histories[(hostname, fee_id)].append({
                "begin_time": begin_time,
                "end_time": end_time,
                "rx": rx,
                "elink": elink,
                "n_samples": n_samples,
            })


    # --------------------------------------------------------------
    # Count real intermediate -> different-intermediate transitions
    # within this run.
    # --------------------------------------------------------------

    for (hostname, fee_id), history in histories.items():

        history.sort(key=lambda x: x["begin_time"])

        entry = get_entry(
            store_number,
            hostname,
            fee_id
        )

        previous = None

        for state in history:

            elink = state["elink"]

            if elink is None:
                previous = None
                continue

            if previous is not None:

                old = previous["elink"]
                new = elink

                if (
                    old is not None
                    and 0 < old < 32
                    and 0 < new < 32
                    and old != new
                ):

                    entry["mid_to_mid_transitions"] += 1
                    entry["transition_breakdown"][(old, new)] += 1

            previous = state


    if ifile % 100 == 0:
        print(
            f"Processed {ifile:4d} / {len(files)} files"
        )


# ----------------------------------------------------------------------
# Select anomalous store/FEE combinations.
#
# For this first pass, retain anything that:
#
#   - contains more than one distinct intermediate value
#
# OR
#
#   - contains an actual intermediate -> different-intermediate
#     transition.
#
# In practice the second condition should imply the first, but keeping
# both explicit makes the intent clear.
# ----------------------------------------------------------------------

results = []

for (store_number, hostname, fee_id), entry in data.items():

    n_intermediate_states = len(entry["intermediate_states"])

    if (
        n_intermediate_states <= 1
        and entry["mid_to_mid_transitions"] == 0
    ):
        continue

    store = stores[store_number]

    intermediate_samples = entry["intermediate_samples"]

    intermediate_seconds = (
        intermediate_samples * SAMPLE_SECONDS
    )

    intermediate_hours = (
        intermediate_seconds / 3600.0
    )

    n_compact = entry["intermediate_compact_states"]

    if n_compact > 0:
        one_sample_fraction = (
            entry["one_sample_intermediate_states"]
            / n_compact
        )
    else:
        one_sample_fraction = 0.0


    state_breakdown = ";".join(
        f"{state}:{count}"
        for state, count in sorted(
            entry["state_samples"].items(),
            key=lambda x: (
                x[0] == "NaN",
                int(x[0]) if x[0] != "NaN" else 999
            )
        )
    )


    transition_breakdown = ";".join(
        f"{old}->{new}:{count}"
        for (old, new), count in sorted(
            entry["transition_breakdown"].items(),
            key=lambda x: (-x[1], x[0])
        )
    )


    results.append({
        "store": store_number,
        "cad_start": store["start"],
        "cad_stop": store["stop"],

        "hostname": hostname,
        "fee_id": fee_id,

        "runs": ",".join(
            str(x) for x in sorted(entry["runs"])
        ),

        "n_runs": len(entry["runs"]),

        "intermediate_states": ",".join(
            str(x)
            for x in sorted(entry["intermediate_states"])
        ),

        "n_intermediate_states": n_intermediate_states,

        "intermediate_samples": intermediate_samples,
        "intermediate_seconds": intermediate_seconds,
        "intermediate_hours": intermediate_hours,

        "mid_to_mid_transitions":
            entry["mid_to_mid_transitions"],

        "intermediate_compact_states":
            entry["intermediate_compact_states"],

        "one_sample_intermediate_states":
            entry["one_sample_intermediate_states"],

        "one_sample_fraction":
            one_sample_fraction,

        "state_breakdown": state_breakdown,

        "transition_breakdown":
            transition_breakdown,
    })


# ----------------------------------------------------------------------
# Severity ordering.
#
# Primary:
#     actual intermediate -> different-intermediate transitions
#
# Secondary:
#     intermediate exposure
#
# Tertiary:
#     number of distinct intermediate states
#
# No threshold or category is imposed.
# ----------------------------------------------------------------------

results.sort(
    key=lambda x: (
        -x["mid_to_mid_transitions"],
        -x["intermediate_seconds"],
        -x["n_intermediate_states"],
        x["store"],
        x["hostname"],
        x["fee_id"],
    )
)


# ----------------------------------------------------------------------
# Write complete catalog.
# ----------------------------------------------------------------------

fields = [
    "store",
    "cad_start",
    "cad_stop",

    "hostname",
    "fee_id",

    "runs",
    "n_runs",

    "intermediate_states",
    "n_intermediate_states",

    "intermediate_samples",
    "intermediate_seconds",
    "intermediate_hours",

    "mid_to_mid_transitions",

    "intermediate_compact_states",
    "one_sample_intermediate_states",
    "one_sample_fraction",

    "state_breakdown",
    "transition_breakdown",
]


with open(OUTPUT_FILE, "w", newline="") as f:

    writer = csv.DictWriter(
        f,
        fieldnames=fields
    )

    writer.writeheader()

    for result in results:
        writer.writerow(result)


# ----------------------------------------------------------------------
# Human-readable summary.
# ----------------------------------------------------------------------

print()
print("TPC E-LINK STORE INSTABILITY CATALOG")
print("====================================")
print()
print("CAD intervals                    :", len(stores))
print("Historian runs                   :", len(runs))
print("Runs assigned to CAD intervals   :", len(run_to_store))
print("Anomalous store/FEE combinations :", len(results))
print("Output                           :", OUTPUT_FILE)
print()

print("SEVERITY ORDER")
print("--------------")
print()

for rank, result in enumerate(results, 1):

    print(
        f"{rank:4d}  "
        f"store={result['store']:3d}  "
        f"{result['hostname']} fee{result['fee_id']:02d}  "
        f"trans={result['mid_to_mid_transitions']:4d}  "
        f"hours={result['intermediate_hours']:8.3f}  "
        f"states={result['intermediate_states']:20s}  "
        f"runs={result['runs']}"
    )

    if result["transition_breakdown"]:
        print(
            "      transitions:",
            result["transition_breakdown"]
        )

    print(
        "      one-sample fraction:",
        f"{result['one_sample_fraction']:.3f}"
    )


print()
print("STORE INSTABILITY ANALYSIS COMPLETE")
