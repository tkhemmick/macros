#!/usr/bin/env python3

import csv
from datetime import datetime, timezone


CAD_FILE = "cad_lumi_counting_clean.csv"
OUTPUT_FILE = "tpc_storewide_dead_fees.csv"


# ----------------------------------------------------------------------
# THE GANG OF EIGHT
#
# These eight (store, FEE) combinations are the final result of the
# store-wide electronics analysis.
#
# Class A:
#   severe configuration instability during the store
#
# Class B:
#   sustained half-card-or-worse configuration pathology
#
# Both have the same operational consequence:
#
#       DEAD_ENTIRE_STORE
#
# "store" is our internal zero-based index into the cleaned CAD
# START/STOP intervals.  It is retained only as provenance.
# ----------------------------------------------------------------------

GANG_OF_EIGHT = [
    # store, hostname, fee_id, class

    # Class A
    (335, "ebdc04", 17, "A"),
    (106, "ebdc17", 11, "A"),
    (561, "ebdc17", 23, "A"),
    (117, "ebdc05",  3, "A"),
    (207, "ebdc13", 16, "A"),

    # Class B
    (472, "ebdc05",  3, "B"),
    (312, "ebdc11", 13, "B"),
    (500, "ebdc09", 11, "B"),
]


def utc_string(t):
    return datetime.fromtimestamp(
        int(t), tz=timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%S+00:00")


# ----------------------------------------------------------------------
# Read the frozen CAD store clock.
#
# cad_lumi_counting_clean.csv contains:
#
#       timestamp,utc,event
#
# with the cleaned sequence:
#
#       START
#       STOP
#       START
#       STOP
#       ...
#
# Our artificial "store" number is simply the zero-based index of these
# START/STOP pairs.
#
# The timestamps, rather than this artificial index, are the permanent
# operational definition of each store-wide mask.
# ----------------------------------------------------------------------

events = []

with open(CAD_FILE, newline="") as f:

    reader = csv.DictReader(f)

    print("CAD columns:", reader.fieldnames)

    required = {"timestamp", "event"}

    if not required.issubset(set(reader.fieldnames or [])):
        raise RuntimeError(
            f"{CAD_FILE} must contain {sorted(required)}; "
            f"columns are {reader.fieldnames}"
        )

    for row in reader:

        events.append({
            "timestamp": int(float(row["timestamp"])),
            "event": row["event"].strip().upper(),
        })


# ----------------------------------------------------------------------
# Verify the cleaned CAD clock really is a complete alternating sequence
# before using it to define a permanent physics artifact.
# ----------------------------------------------------------------------

if len(events) % 2 != 0:
    raise RuntimeError(
        f"CAD event count is odd: {len(events)}"
    )


stores = {}

for i in range(0, len(events), 2):

    start_event = events[i]
    stop_event = events[i + 1]

    store = i // 2

    if start_event["event"] != "START":
        raise RuntimeError(
            f"Expected START for store {store}, "
            f"found {start_event['event']}"
        )

    if stop_event["event"] != "STOP":
        raise RuntimeError(
            f"Expected STOP for store {store}, "
            f"found {stop_event['event']}"
        )

    start = start_event["timestamp"]
    stop = stop_event["timestamp"]

    if stop <= start:
        raise RuntimeError(
            f"Invalid interval for store {store}: "
            f"{start} -> {stop}"
        )

    stores[store] = (start, stop)


print(
    f"Constructed {len(stores)} CAD START/STOP intervals"
)


# ----------------------------------------------------------------------
# Attach the independently determined CAD timestamps to the already
# established Gang of Eight.
# ----------------------------------------------------------------------

output = []

for store, hostname, fee_id, episode_class in GANG_OF_EIGHT:

    if store not in stores:
        raise RuntimeError(
            f"Store {store} not found in CAD intervals"
        )

    cad_start, cad_stop = stores[store]

    output.append({
        "store": store,

        "cad_start": cad_start,
        "cad_stop": cad_stop,

        "cad_start_utc": utc_string(cad_start),
        "cad_stop_utc": utc_string(cad_stop),

        "hostname": hostname,
        "fee_id": fee_id,

        "class": episode_class,
        "action": "DEAD_ENTIRE_STORE",
    })


# Chronological order is most useful in the permanent artifact.

output.sort(key=lambda x: x["cad_start"])


fields = [
    "store",
    "cad_start",
    "cad_stop",
    "cad_start_utc",
    "cad_stop_utc",
    "hostname",
    "fee_id",
    "class",
    "action",
]


with open(OUTPUT_FILE, "w", newline="") as f:

    writer = csv.DictWriter(
        f,
        fieldnames=fields
    )

    writer.writeheader()
    writer.writerows(output)


# ----------------------------------------------------------------------
# Human-readable verification.
# ----------------------------------------------------------------------

print()
print("THE GANG OF EIGHT")
print("=================")
print()

for row in output:

    print(
        f"store {row['store']:3d}  "
        f"{row['hostname']} fee{row['fee_id']:02d}  "
        f"class {row['class']}  "
        f"{row['cad_start']} -> {row['cad_stop']}  "
        f"{row['cad_start_utc']} -> {row['cad_stop_utc']}"
    )


print()
print(
    f"Wrote {len(output)} entries to {OUTPUT_FILE}"
)
