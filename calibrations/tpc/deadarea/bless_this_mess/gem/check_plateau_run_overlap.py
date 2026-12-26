#!/usr/bin/env python3

import csv
from sqlalchemy import create_engine, text

GEM = "N.01.R2.G4"
PERIOD = "AuAu"

PLATEAU_FILE = "tpc_gem_plateaus.csv"
RUNLIST_FILE = "alltpc_runlist_PRUNED.txt"

DB_URL = "postgresql://phnxrc@sphnxdaqdbreplica.sdcc.bnl.gov/daq"


# ------------------------------------------------------------
# Find all plateaus for this GEM/period and identify the highest
# ------------------------------------------------------------

plateaus = []

with open(PLATEAU_FILE, newline="") as f:
    reader = csv.DictReader(f)

    for row in reader:
        if row["ch_name"] != GEM:
            continue
        if row["beam_period"] != PERIOD:
            continue

        plateaus.append({
            "index": int(row["plateau_index"]),
            "begin": int(row["begin_time"]),
            "end": int(row["end_time"]),
            "napp": float(row["N_app_plateau"]),
            "highest": int(row["is_highest"]) != 0,
            "npoints": int(row["n_points"]),
        })


if not plateaus:
    raise RuntimeError(f"No plateaus found for {GEM} in {PERIOD}")

print()
print(f"{GEM}  {PERIOD}")
print("-" * 72)
print("plateau   N_app       begin_time     end_time       points   highest")

for p in plateaus:
    flag = "YES" if p["highest"] else ""
    print(
        f"{p['index']:7d}   "
        f"{p['napp']:8.4f}   "
        f"{p['begin']:12d}   "
        f"{p['end']:12d}   "
        f"{p['npoints']:6d}   "
        f"{flag}"
    )


highest = [p for p in plateaus if p["highest"]]

if len(highest) != 1:
    raise RuntimeError(
        f"Expected exactly one highest plateau, found {len(highest)}"
    )

target = highest[0]

print()
print("Target highest plateau:")
print(
    f"  N_app = {target['napp']:.6f}"
    f"   time = {target['begin']} -> {target['end']}"
)


# ------------------------------------------------------------
# Read current PRUNED run list
# ------------------------------------------------------------

runs = []

with open(RUNLIST_FILE) as f:
    for line in f:
        line = line.strip()

        if not line or line.startswith("#"):
            continue

        # Allows either a bare run number or extra columns afterward.
        runs.append(int(line.split()[0]))

runset = set(runs)

print()
print(f"Read {len(runset)} runs from {RUNLIST_FILE}")


# ------------------------------------------------------------
# Query DAQ DB for runs overlapping the target plateau
#
# We intentionally query by TIME first, then require membership
# in our PRUNED run list.
# ------------------------------------------------------------

engine = create_engine(DB_URL)

query = text("""
SELECT
    runnumber,
    extract(epoch from brtimestamp AT TIME ZONE 'America/New_York') AS begin_run,
    extract(epoch from ertimestamp AT TIME ZONE 'America/New_York') AS end_run
FROM run
WHERE ertimestamp IS NOT NULL
  AND extract(epoch from brtimestamp AT TIME ZONE 'America/New_York') <= :plateau_end
  AND extract(epoch from ertimestamp AT TIME ZONE 'America/New_York') >= :plateau_begin
ORDER BY runnumber
""")


affected = []

with engine.connect() as conn:
    result = conn.execute(
        query,
        {
            "plateau_begin": target["begin"],
            "plateau_end": target["end"],
        },
    )

    for row in result:
        run = int(row.runnumber)

        if run not in runset:
            continue

        begin_run = int(row.begin_run)
        end_run = int(row.end_run)

        overlap_begin = max(begin_run, target["begin"])
        overlap_end = min(end_run, target["end"])
        overlap = max(0, overlap_end - overlap_begin)

        affected.append(
            (run, begin_run, end_run, overlap)
        )


# ------------------------------------------------------------
# Report
# ------------------------------------------------------------

print()
print("PRUNED runs overlapping highest plateau")
print("-" * 72)
print("run       begin_run      end_run        overlap_seconds")

total_overlap = 0

for run, begin_run, end_run, overlap in affected:
    print(
        f"{run:6d}   "
        f"{begin_run:12d}   "
        f"{end_run:12d}   "
        f"{overlap:8d}"
    )
    total_overlap += overlap

print("-" * 72)
print(f"Affected runs : {len(affected)}")
print(f"Total overlap : {total_overlap} seconds")
# ------------------------------------------------------------
# Put this exclusion into context of total retained AuAu run time
# ------------------------------------------------------------

AUAU_FIRST_RUN = 64657
AUAU_LAST_RUN  = 78954

query_auau = text("""
SELECT
    runnumber,
    extract(epoch from brtimestamp AT TIME ZONE 'America/New_York') AS begin_run,
    extract(epoch from ertimestamp AT TIME ZONE 'America/New_York') AS end_run
FROM run
WHERE runnumber >= :first_run
  AND runnumber <= :last_run
  AND ertimestamp IS NOT NULL
ORDER BY runnumber
""")

total_auau_time = 0
n_auau_runs = 0

with engine.connect() as conn:
    result = conn.execute(
        query_auau,
        {
            "first_run": AUAU_FIRST_RUN,
            "last_run": AUAU_LAST_RUN,
        },
    )

    for row in result:
        run = int(row.runnumber)

        # Only count runs surviving our present PRUNED list
        if run not in runset:
            continue

        begin_run = int(row.begin_run)
        end_run   = int(row.end_run)

        total_auau_time += end_run - begin_run
        n_auau_runs += 1


fraction = total_overlap / total_auau_time
percent = 100.0 * fraction

print("AuAu retained-run context")
print("-" * 72)
print(f"Retained AuAu runs      : {n_auau_runs}")
print(f"Total retained AuAu time: {total_auau_time} seconds")
print(f"                       = {total_auau_time / 3600.0:.2f} hours")
print(f"                       = {total_auau_time / 86400.0:.2f} days")
print()
print(f"Candidate excluded time : {total_overlap} seconds")
print(f"                       = {total_overlap / 3600.0:.2f} hours")
print(f"Fraction removed        : {fraction:.6f}")
print(f"Percent removed         : {percent:.4f} %")
total_affected_run_time = sum(
    end_run - begin_run
    for run, begin_run, end_run, overlap in affected
)

print()
print(f"Full time in affected runs : {total_affected_run_time} seconds")
print(f"                           = {total_affected_run_time / 3600.0:.2f} hours")
print(f"Fraction of AuAu removed   : {total_affected_run_time / total_auau_time:.6f}")
print(f"Percent of AuAu removed    : {100.0 * total_affected_run_time / total_auau_time:.4f} %")
print()
