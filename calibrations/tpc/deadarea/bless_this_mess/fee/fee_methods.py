
from pathlib import Path

base = Path("fee_intervals")
runs = sorted(base.glob("run_*"))

print("Run directories:", len(runs))

for filename in ("fee_intervals.csv", "fee_run_summary.csv"):
    missing = [p.name for p in runs
               if not (p / filename).is_file()]
    empty = [p.name for p in runs
             if (p / filename).is_file()
             and (p / filename).stat().st_size == 0]

    print(f"{filename}: missing={len(missing)}, empty={len(empty)}")
    if missing:
        print("  First missing:", missing[:10])
    if empty:
        print("  First empty:", empty[:10])
