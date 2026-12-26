import csv
import glob
import os

with open("run_to_store.csv") as f:
    mapped = {int(row["run"]) for row in csv.DictReader(f)}

completed = {
    int(os.path.basename(path).split("_")[-1].replace(".csv", ""))
    for path in glob.glob("onlmon/csv/tpc_run_summary_*.csv")
}

missing = sorted(mapped - completed)
extra = sorted(completed - mapped)

print(f"Mapped runs:              {len(mapped)}")
print(f"Completed runs:           {len(completed)}")
print(f"Mapped but not completed: {len(missing)}")
print(f"Completed but not mapped: {len(extra)}")
print()
print("First 30 missing runs:", missing[:30])

with open("missing_completion.txt", "w") as f:
    for run in missing:
        f.write(f"{run}\n")
        
