#!/usr/bin/env python3

import csv
from collections import defaultdict
from sqlalchemy import create_engine, text


PURPLE_FILE = "tpc_gem_purple_intervals.csv"
RUNLIST_FILE = "alltpc_runlist_PRUNED.txt"

DB_URL = "postgresql://phnxrc@sphnxdaqdbreplica.sdcc.bnl.gov/daq"

PERIOD_RUN_RANGES = {
    "AuAu": (64657, 78954),
    "pp":   (79145, 81668),
    "OO":   (82374, 82703),
}


# ------------------------------------------------------------
# Read nonzero purple intervals.
#
# Every row here is an independent coverage requirement.
# We intentionally DO NOT merge separated intervals having
# the same GEM and the same N_purple.
# ------------------------------------------------------------

targets = []

with open(PURPLE_FILE, newline="") as f:
    reader = csv.DictReader(f)

    for row in reader:

        n = int(row["N_purple"])

        if n <= 0:
            continue

        targets.append({
            "id": len(targets),
            "period": row["beam_period"],
            "gem": row["ch_name"],
            "purple_index": int(row["purple_index"]),
            "begin": int(row["begin_time"]),
            "end": int(row["end_time"]),
            "n": n,
            "source": row["source"],
        })


print()
print("TPC GEM STRIPE-LOCALIZATION RUN SELECTION")
print("-----------------------------------------")
print(f"Nonzero purple intervals : {len(targets)}")


# ------------------------------------------------------------
# Read retained production run list.
# ------------------------------------------------------------

runset = set()

with open(RUNLIST_FILE) as f:
    for line in f:

        line = line.strip()

        if not line or line.startswith("#"):
            continue

        runset.add(int(line.split()[0]))


# ------------------------------------------------------------
# Fetch run times for all three beam periods.
# ------------------------------------------------------------

engine = create_engine(DB_URL)

query = text("""
SELECT
    runnumber,
    extract(epoch from brtimestamp AT TIME ZONE 'America/New_York')
        AS begin_run,
    extract(epoch from ertimestamp AT TIME ZONE 'America/New_York')
        AS end_run
FROM run
WHERE runnumber >= :first_run
  AND runnumber <= :last_run
  AND ertimestamp IS NOT NULL
ORDER BY runnumber
""")


runs = []

with engine.connect() as conn:

    for period, (first_run, last_run) in PERIOD_RUN_RANGES.items():

        result = conn.execute(
            query,
            {
                "first_run": first_run,
                "last_run": last_run,
            },
        )

        for row in result:

            run = int(row.runnumber)

            if run not in runset:
                continue

            begin = int(row.begin_run)
            end = int(row.end_run)

            if end <= begin:
                continue

            midpoint = (begin + end) // 2

            runs.append({
                "run": run,
                "period": period,
                "begin": begin,
                "end": end,
                "midpoint": midpoint,
            })


print(f"Candidate retained runs    : {len(runs)}")


# ------------------------------------------------------------
# Determine which purple intervals each run samples.
#
# Conservative rule:
#
#     RUN MIDPOINT must lie inside purple interval.
#
# This avoids choosing runs that merely graze a transition.
# ------------------------------------------------------------

coverage = {}

for r in runs:

    covered = set()

    for t in targets:

        if t["period"] != r["period"]:
            continue

        if t["begin"] <= r["midpoint"] < t["end"]:
            covered.add(t["id"])

    if covered:
        coverage[r["run"]] = covered


print(f"Runs covering >=1 target  : {len(coverage)}")


# ------------------------------------------------------------
# Check that every target can be sampled.
# ------------------------------------------------------------

covering_runs = defaultdict(list)

for run, covered in coverage.items():
    for tid in covered:
        covering_runs[tid].append(run)


uncovered = [
    t for t in targets
    if not covering_runs[t["id"]]
]

if uncovered:

    print()
    print("UNSAMPLED PURPLE INTERVALS")
    print("--------------------------")

    for t in uncovered:
        print(
            f"{t['period']:4s} "
            f"{t['gem']:14s} "
            f"purple={t['purple_index']:2d} "
            f"N={t['n']:2d} "
            f"{t['begin']} -> {t['end']}"
        )

    raise RuntimeError(
        f"{len(uncovered)} purple intervals have no "
        "retained run midpoint inside them"
    )


# ------------------------------------------------------------
# Collapse runs with identical coverage.
#
# For identical coverage, prefer the LONGEST run.
# ------------------------------------------------------------

run_info = {
    r["run"]: r
    for r in runs
}

best_for_coverage = {}

for run, covered in coverage.items():

    key = frozenset(covered)

    if key not in best_for_coverage:
        best_for_coverage[key] = run
        continue

    oldrun = best_for_coverage[key]

    oldlen = (
        run_info[oldrun]["end"] -
        run_info[oldrun]["begin"]
    )

    newlen = (
        run_info[run]["end"] -
        run_info[run]["begin"]
    )

    if newlen > oldlen:
        best_for_coverage[key] = run


coverage = {
    run: set(key)
    for key, run in best_for_coverage.items()
}


print(f"After identical-set merge : {len(coverage)}")


# ------------------------------------------------------------
# Remove strictly dominated runs.
#
# If everything covered by A is also covered by B, A can never
# improve the minimum number of selected runs.
# ------------------------------------------------------------

run_numbers = list(coverage)

dominated = set()

for i, a in enumerate(run_numbers):

    if a in dominated:
        continue

    ca = coverage[a]

    for b in run_numbers:

        if a == b:
            continue

        cb = coverage[b]

        if ca < cb:
            dominated.add(a)
            break


for run in dominated:
    del coverage[run]


print(f"After dominance pruning   : {len(coverage)}")


# ------------------------------------------------------------
# Rebuild target -> candidate runs after pruning.
# ------------------------------------------------------------

covering_runs = defaultdict(list)

for run, covered in coverage.items():
    for tid in covered:
        covering_runs[tid].append(run)


ALL_TARGETS = set(range(len(targets)))


# ------------------------------------------------------------
# Greedy solution first.
#
# This gives branch-and-bound an initial upper bound.
# ------------------------------------------------------------

remaining = set(ALL_TARGETS)
greedy = []

while remaining:

    run = max(
        coverage,
        key=lambda r: len(coverage[r] & remaining)
    )

    gain = coverage[run] & remaining

    if not gain:
        raise RuntimeError("Greedy cover became stuck")

    greedy.append(run)
    remaining -= gain


best_solution = list(greedy)

print(f"Greedy solution           : {len(greedy)} runs")


# ------------------------------------------------------------
# Exact branch-and-bound set cover.
#
# At each step choose the uncovered target having the fewest
# candidate runs. This is usually a very strong branching rule.
# ------------------------------------------------------------

def search(selected, covered):

    global best_solution

    if len(selected) >= len(best_solution):
        return

    if covered == ALL_TARGETS:
        best_solution = list(selected)

        print(
            "New best exact solution   : "
            f"{len(best_solution)} runs"
        )
        return

    remaining = ALL_TARGETS - covered

    # Pick hardest remaining target.
    target = min(
        remaining,
        key=lambda tid:
            sum(
                1
                for run in covering_runs[tid]
                if coverage[run] - covered
            )
    )

    candidates = [
        run
        for run in covering_runs[target]
        if coverage[run] - covered
    ]

    # Try largest gains first.
    candidates.sort(
        key=lambda r:
            len(coverage[r] - covered),
        reverse=True
    )

    for run in candidates:

        search(
            selected + [run],
            covered | coverage[run]
        )


search([], set())


best_solution.sort()


# ------------------------------------------------------------
# Final report.
# ------------------------------------------------------------

print()
print("FINAL MINIMUM RUN LIST")
print("----------------------")

for run in best_solution:

    r = run_info[run]

    print(
        f"{run}  "
        f"{r['period']:4s}  "
        f"covers {len(coverage[run]):3d} "
        "purple intervals"
    )


print()
print("RUN NUMBERS ONLY")
print("----------------")

print(" ".join(str(r) for r in best_solution))


# ------------------------------------------------------------
# Verify final coverage.
# ------------------------------------------------------------

final_coverage = set()

for run in best_solution:
    final_coverage |= coverage[run]

if final_coverage != ALL_TARGETS:
    raise RuntimeError("Final solution does not cover all targets")


# ------------------------------------------------------------
# Write selected-run summary.
# ------------------------------------------------------------

with open(
    "tpc_gem_stripe_localization_runs.csv",
    "w",
    newline=""
) as f:

    writer = csv.writer(f)

    writer.writerow([
        "run",
        "beam_period",
        "begin_time",
        "end_time",
        "midpoint",
        "n_purple_intervals_covered",
    ])

    for run in best_solution:

        r = run_info[run]

        writer.writerow([
            run,
            r["period"],
            r["begin"],
            r["end"],
            r["midpoint"],
            len(coverage[run]),
        ])


# ------------------------------------------------------------
# Write complete coverage audit.
# ------------------------------------------------------------

with open(
    "tpc_gem_stripe_localization_coverage.csv",
    "w",
    newline=""
) as f:

    writer = csv.writer(f)

    writer.writerow([
        "beam_period",
        "ch_name",
        "purple_index",
        "N_purple",
        "begin_time",
        "end_time",
        "selected_run",
    ])

    for t in targets:

        selected = [
            run
            for run in best_solution
            if t["id"] in coverage[run]
        ]

        if not selected:
            raise RuntimeError(
                f"Target {t['id']} lost from final coverage"
            )

        # More than one selected run may happen to cover a target.
        # Record all of them.
        writer.writerow([
            t["period"],
            t["gem"],
            t["purple_index"],
            t["n"],
            t["begin"],
            t["end"],
            ";".join(str(x) for x in selected),
        ])


print()
print("Wrote:")
print("  tpc_gem_stripe_localization_runs.csv")
print("  tpc_gem_stripe_localization_coverage.csv")
print()
