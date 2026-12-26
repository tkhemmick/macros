#!/usr/bin/env python3

import csv
from sqlalchemy import create_engine, text

PERIOD = "AuAu"

CASES = [
    ("Short",  "N.01.R2.G4"),
    ("Short",  "N.12.R3.G4"),
    ("Short",  "S.08.R2.G4"),
    ("Short",  "S.09.R3.G4"),
    ("Medium", "N.02.R1.G4"),
    ("Medium", "S.04.R3.G4"),
    ("Long",   "S.02.R1.G4"),
    ("Long",   "S.08.R3.G4"),
]

PLATEAU_FILE = "tpc_gem_plateaus.csv"
RUNLIST_FILE = "alltpc_runlist_PRUNED.txt"

AUAU_FIRST_RUN = 64657
AUAU_LAST_RUN  = 78954

DB_URL = "postgresql://phnxrc@sphnxdaqdbreplica.sdcc.bnl.gov/daq"

def run_cost(begin_time, end_time, auau_runs):

    affected = []

    for run, begin_run, end_run in auau_runs:

        overlap_begin = max(begin_run, begin_time)
        overlap_end   = min(end_run, end_time)

        if overlap_end > overlap_begin:
            affected.append((run, begin_run, end_run))

    seconds = sum(
        end_run - begin_run
        for run, begin_run, end_run in affected
    )

    return affected, seconds

# ------------------------------------------------------------
# Read the plateau table
# ------------------------------------------------------------

plateaus = {}

with open(PLATEAU_FILE, newline="") as f:
    reader = csv.DictReader(f)

    for row in reader:
        if row["beam_period"] != PERIOD:
            continue

        gem = row["ch_name"]

        if gem not in {g for _, g in CASES}:
            continue

        p = {
            "index": int(row["plateau_index"]),
            "begin": int(row["begin_time"]),
            "end": int(row["end_time"]),
            "napp": float(row["N_app_plateau"]),
            "highest": int(row["is_highest"]) != 0,
            "npoints": int(row["n_points"]),
        }

        plateaus.setdefault(gem, []).append(p)

for gem in plateaus:
    plateaus[gem].sort(key=lambda p: p["begin"])
        
# ------------------------------------------------------------
# Find exactly one highest plateau for each case
# ------------------------------------------------------------

targets = {}

for classification, gem in CASES:

    plist = plateaus[gem]

    highest_indices = [
        i for i, p in enumerate(plist)
        if p["highest"]
    ]

    if len(highest_indices) != 1:
        raise RuntimeError(
            f"{gem}: expected exactly one highest plateau, "
            f"found {len(highest_indices)}"
        )

    i = highest_indices[0]
    p = plist[i]

    if i == 0 or i == len(plist) - 1:
        bracket_begin = None
        bracket_end = None
    else:
        bracket_begin = plist[i - 1]["end"]
        bracket_end = plist[i + 1]["begin"]

    targets[gem] = {
        "plateau": p,
        "bracket_begin": bracket_begin,
        "bracket_end": bracket_end,
    }
    
# ------------------------------------------------------------
# Read current PRUNED run list
# ------------------------------------------------------------

runset = set()

with open(RUNLIST_FILE) as f:
    for line in f:
        line = line.strip()

        if not line or line.startswith("#"):
            continue

        runset.add(int(line.split()[0]))


# ------------------------------------------------------------
# Fetch retained AuAu run times once.
#
# Everything below works from this fixed population, so every
# candidate is evaluated independently against exactly the same
# current PRUNED AuAu sample.
# ------------------------------------------------------------

engine = create_engine(DB_URL)

query = text("""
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

auau_runs = []

with engine.connect() as conn:
    result = conn.execute(
        query,
        {
            "first_run": AUAU_FIRST_RUN,
            "last_run": AUAU_LAST_RUN,
        },
    )

    for row in result:
        run = int(row.runnumber)

        if run not in runset:
            continue

        begin_run = int(row.begin_run)
        end_run = int(row.end_run)

        if end_run <= begin_run:
            continue

        auau_runs.append((run, begin_run, end_run))


total_auau_time = sum(
    end_run - begin_run
    for run, begin_run, end_run in auau_runs
)


print()
print("TPC AuAu HIGH-PLATEAU COST SURVEY")
print("---------------------------------")
print(f"Retained AuAu runs : {len(auau_runs)}")
print(f"Retained AuAu time : {total_auau_time} seconds")
print(f"                   : {total_auau_time / 3600.0:.2f} hours")
print(f"                   : {total_auau_time / 86400.0:.2f} days")
print()



# ------------------------------------------------------------
# Evaluate each candidate INDEPENDENTLY.
#
# For each GEM calculate TWO costs:
#
#   green:
#       only the measured highest-plateau interval
#
#   bracketed:
#       from the END of the preceding plateau through the
#       BEGINNING of the following plateau
#
# Both are evaluated against the SAME unchanged PRUNED run list.
# ------------------------------------------------------------

results = []

for classification, gem in CASES:

    target = targets[gem]
    p = target["plateau"]

    # Cost using only the measured green plateau.
    green_runs, green_seconds = run_cost(
        p["begin"],
        p["end"],
        auau_runs
    )

    green_percent = (
        100.0 * green_seconds / total_auau_time
        if total_auau_time > 0 else 0.0
    )

    # Cost using the wider bracketed interval.
    if target["bracket_begin"] is not None:

        bracket_runs, bracket_seconds = run_cost(
            target["bracket_begin"],
            target["bracket_end"],
            auau_runs
        )

        bracket_percent = (
            100.0 * bracket_seconds / total_auau_time
            if total_auau_time > 0 else 0.0
        )

    else:
        bracket_runs = None
        bracket_seconds = None
        bracket_percent = None

    plateau_wall_time = p["end"] - p["begin"]

    if target["bracket_begin"] is not None:
        bracket_wall_time = (
            target["bracket_end"] - target["bracket_begin"]
        )
    else:
        bracket_wall_time = None

    results.append({
        "class": classification,
        "gem": gem,
        "napp": p["napp"],
        "npoints": p["npoints"],

        "green_begin": p["begin"],
        "green_end": p["end"],
        "green_wall_days": plateau_wall_time / 86400.0,
        "green_runs": [x[0] for x in green_runs],
        "green_nruns": len(green_runs),
        "green_seconds": green_seconds,
        "green_hours": green_seconds / 3600.0,
        "green_percent": green_percent,

        "bracket_begin": target["bracket_begin"],
        "bracket_end": target["bracket_end"],
        "bracket_wall_days":
            bracket_wall_time / 86400.0
            if bracket_wall_time is not None else None,

        "bracket_runs":
            [x[0] for x in bracket_runs]
            if bracket_runs is not None else None,

        "bracket_nruns":
            len(bracket_runs)
            if bracket_runs is not None else None,

        "bracket_seconds": bracket_seconds,
        "bracket_percent": bracket_percent,
    })


# ------------------------------------------------------------
# Main comparison table
# ------------------------------------------------------------

print("GREEN VERSUS BRACKETED COST")
print("-" * 112)

print(
    f"{'Class':<8}"
    f"{'GEM':<14}"
    f"{'N_app':>9}"
    f"{'Green d':>10}"
    f"{'Bracket d':>11}"
    f"{'G runs':>9}"
    f"{'B runs':>9}"
    f"{'Green %':>11}"
    f"{'Bracket %':>12}"
    f"{'Added %':>10}"
)

print("-" * 112)

for r in results:

    if r["bracket_percent"] is None:
        bracket_days = "UNBRACKET"
        bracket_runs = "----"
        bracket_percent = "----"
        added_percent = "----"
    else:
        bracket_days = f"{r['bracket_wall_days']:.2f}"
        bracket_runs = f"{r['bracket_nruns']}"
        bracket_percent = f"{r['bracket_percent']:.4f}"
        added_percent = (
            f"{r['bracket_percent'] - r['green_percent']:.4f}"
        )

    print(
        f"{r['class']:<8}"
        f"{r['gem']:<14}"
        f"{r['napp']:9.4f}"
        f"{r['green_wall_days']:10.2f}"
        f"{bracket_days:>11}"
        f"{r['green_nruns']:9d}"
        f"{bracket_runs:>9}"
        f"{r['green_percent']:11.4f}"
        f"{bracket_percent:>12}"
        f"{added_percent:>10}"
    )

print("-" * 112)


# ------------------------------------------------------------
# Sort by BRACKETED physics cost
# ------------------------------------------------------------

print()
print("SORTED BY BRACKETED AuAu EXPOSURE COST")
print("-" * 90)

sortable = [
    r for r in results
    if r["bracket_percent"] is not None
]

for r in sorted(sortable, key=lambda x: x["bracket_percent"]):

    added = r["bracket_percent"] - r["green_percent"]

    print(
        f"{r['class']:<8} "
        f"{r['gem']:<14} "
        f"green={r['green_percent']:7.4f}%   "
        f"bracket={r['bracket_percent']:7.4f}%   "
        f"added={added:7.4f}%"
    )


# ------------------------------------------------------------
# Detailed run comparison.
#
# Show ONLY the additional runs introduced by bracketing.
# This makes it easy to see what the unknown gaps actually cost.
# ------------------------------------------------------------

print()
print("ADDITIONAL RUNS INTRODUCED BY BRACKETING")
print("-----------------------------------------")

for r in results:

    print()
    print(
        f"{r['class']:6s}  {r['gem']}  "
        f"N_app={r['napp']:.4f}"
    )

    if r["bracket_runs"] is None:
        print("  Cannot bracket this plateau on both sides.")
        continue

    green_set = set(r["green_runs"])
    bracket_set = set(r["bracket_runs"])

    extra_runs = sorted(bracket_set - green_set)

    print(
        f"  Green interval   : "
        f"{r['green_begin']} -> {r['green_end']}"
    )

    print(
        f"  Bracket interval : "
        f"{r['bracket_begin']} -> {r['bracket_end']}"
    )

    if extra_runs:
        print(
            "  Additional runs  : "
            + " ".join(str(run) for run in extra_runs)
        )
    else:
        print("  Additional runs  : NONE")


print()

