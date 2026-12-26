#!/usr/bin/env python3

import csv
from collections import Counter, defaultdict


INPUT = "elink_store_instability.csv"

A_OUTPUT = "elink_store_episodes_A.csv"
REMAINDER_OUTPUT = "elink_store_instability_after_A.csv"
FEE_HISTORY_OUTPUT = "elink_store_episode_history_after_A.csv"

# ----------------------------------------------------------------------
# Empirical Class-A definition.
#
# This is intentionally an EPISODE definition, not a physical-FEE
# definition.
#
# The observed severity spectrum has five episodes with 151--439
# intermediate->different-intermediate transitions.  The next episode
# has only 12.
#
# Therefore the natural empirical boundary is:
#
#       mid_to_mid_transitions >= 100
#
# 100 is not claimed to have physical significance.  It simply lies
# comfortably inside the large observed gap 12 ... 151.
# ----------------------------------------------------------------------

A_MIN_TRANSITIONS = 100


def read_rows(filename):

    rows = []

    with open(filename, newline="") as f:

        reader = csv.DictReader(f)

        for row in reader:

            # Preserve every original field, but convert the quantities
            # needed for sorting/classification.

            row["_store"] = int(row["store"])
            row["_fee_id"] = int(row["fee_id"])

            row["_transitions"] = int(
                row["mid_to_mid_transitions"]
            )

            row["_hours"] = float(
                row["intermediate_hours"]
            )

            row["_nstates"] = int(
                row["n_intermediate_states"]
            )

            rows.append(row)

    return rows


def clean_row(row):

    return {
        key: value
        for key, value in row.items()
        if not key.startswith("_")
    }


rows = read_rows(INPUT)

if not rows:
    raise RuntimeError("No rows found in input file")


original_fields = [
    key for key in rows[0].keys()
    if not key.startswith("_")
]


# ----------------------------------------------------------------------
# Split EPISODES.
#
# Absolutely crucial:
#
# If ebdc04 fee17 is Class A in store 335, ONLY
#
#       (store 335, ebdc04, fee17)
#
# is removed.
#
# ebdc04 fee17 remains fully eligible for study in every other store.
# ----------------------------------------------------------------------

class_A = []
remainder = []

for row in rows:

    if row["_transitions"] >= A_MIN_TRANSITIONS:
        class_A.append(row)
    else:
        remainder.append(row)


class_A.sort(
    key=lambda x: (
        -x["_transitions"],
        -x["_hours"],
        x["_store"],
        x["hostname"],
        x["_fee_id"],
    )
)

remainder.sort(
    key=lambda x: (
        -x["_transitions"],
        -x["_hours"],
        -x["_nstates"],
        x["_store"],
        x["hostname"],
        x["_fee_id"],
    )
)


# ----------------------------------------------------------------------
# Freeze permanent Class-A episode catalog.
# ----------------------------------------------------------------------

with open(A_OUTPUT, "w", newline="") as f:

    writer = csv.DictWriter(
        f,
        fieldnames=original_fields
    )

    writer.writeheader()

    for row in class_A:
        writer.writerow(clean_row(row))


# ----------------------------------------------------------------------
# Write the trimmed instability universe.
#
# This contains EVERY non-A episode from the original analysis,
# including episodes belonging to physical FEEs that appear in A.
# ----------------------------------------------------------------------

with open(REMAINDER_OUTPUT, "w", newline="") as f:

    writer = csv.DictWriter(
        f,
        fieldnames=original_fields
    )

    writer.writeheader()

    for row in remainder:
        writer.writerow(clean_row(row))


# ----------------------------------------------------------------------
# Build a physical-FEE history across the currently identified
# anomalous episodes.
#
# This is diagnostic only.  It does NOT classify physical FEEs.
# ----------------------------------------------------------------------

fee_history = defaultdict(list)

for row in rows:

    key = (
        row["hostname"],
        row["_fee_id"]
    )

    if row["_transitions"] >= A_MIN_TRANSITIONS:
        label = "A"
    else:
        label = "UNCLASSIFIED"

    fee_history[key].append(
        (
            row["_store"],
            label,
            row["_transitions"],
            row["_hours"],
            row["intermediate_states"],
            row["runs"],
        )
    )


history_fields = [
    "hostname",
    "fee_id",
    "store",
    "current_class",
    "mid_to_mid_transitions",
    "intermediate_hours",
    "intermediate_states",
    "runs",
]


with open(FEE_HISTORY_OUTPUT, "w", newline="") as f:

    writer = csv.DictWriter(
        f,
        fieldnames=history_fields
    )

    writer.writeheader()

    for (hostname, fee_id) in sorted(fee_history):

        episodes = sorted(fee_history[(hostname, fee_id)])

        for (
            store,
            label,
            transitions,
            hours,
            states,
            runs,
        ) in episodes:

            writer.writerow({
                "hostname": hostname,
                "fee_id": fee_id,
                "store": store,
                "current_class": label,
                "mid_to_mid_transitions": transitions,
                "intermediate_hours": hours,
                "intermediate_states": states,
                "runs": runs,
            })


# ----------------------------------------------------------------------
# Summary.
# ----------------------------------------------------------------------

print()
print("TPC E-LINK STORE EPISODE CLASSIFICATION: STAGE A")
print("================================================")
print()

print("Input anomalous episodes :", len(rows))
print("Class A episodes         :", len(class_A))
print("Remaining episodes       :", len(remainder))
print()


print("CLASS A")
print("-------")

for row in class_A:

    print(
        f"store={row['_store']:3d}  "
        f"{row['hostname']} fee{row['_fee_id']:02d}  "
        f"trans={row['_transitions']:4d}  "
        f"hours={row['_hours']:7.3f}  "
        f"states={row['intermediate_states']}  "
        f"runs={row['runs']}"
    )


# ----------------------------------------------------------------------
# Check whether any physical FEE represented in A ALSO occurs elsewhere
# in the anomalous-episode catalog.
# ----------------------------------------------------------------------

A_fees = {
    (row["hostname"], row["_fee_id"])
    for row in class_A
}

other_by_A_fee = defaultdict(list)

for row in remainder:

    key = (
        row["hostname"],
        row["_fee_id"]
    )

    if key in A_fees:
        other_by_A_fee[key].append(row)


print()
print("OTHER ANOMALOUS EPISODES ON CLASS-A PHYSICAL FEEs")
print("-------------------------------------------------")

if not other_by_A_fee:

    print("None.")

else:

    for hostname, fee_id in sorted(A_fees):

        others = other_by_A_fee.get(
            (hostname, fee_id), []
        )

        if not others:
            continue

        print()
        print(f"{hostname} fee{fee_id:02d}")

        others.sort(
            key=lambda x: x["_store"]
        )

        for row in others:

            print(
                f"    store={row['_store']:3d}  "
                f"trans={row['_transitions']:4d}  "
                f"hours={row['_hours']:7.3f}  "
                f"states={row['intermediate_states']}  "
                f"runs={row['runs']}"
            )


print()
print("NEXT SEVERITY SPECTRUM AFTER REMOVING ONLY A EPISODES")
print("-----------------------------------------------------")
print()

for rank, row in enumerate(remainder, 1):

    print(
        f"{rank:4d}  "
        f"store={row['_store']:3d}  "
        f"{row['hostname']} fee{row['_fee_id']:02d}  "
        f"trans={row['_transitions']:4d}  "
        f"hours={row['_hours']:8.3f}  "
        f"states={row['intermediate_states']:20s}  "
        f"runs={row['runs']}"
    )


print()
print("Wrote :", A_OUTPUT)
print("Wrote :", REMAINDER_OUTPUT)
print("Wrote :", FEE_HISTORY_OUTPUT)

print()
print("STAGE-A CLASSIFICATION COMPLETE")
