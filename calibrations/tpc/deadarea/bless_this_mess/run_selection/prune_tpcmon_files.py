#!/usr/bin/env python3
"""Fast metadata-only TPCMON completeness scan; no ROOT files opened."""
from pathlib import Path
import csv

runlist = Path('../../alltpc_runlist_PRUNED.txt')
base = Path('../../TPCMON')
out = Path('../../onlmon/monitor_stats')
out.mkdir(parents=True, exist_ok=True)

runs = sorted({int(line.split()[0]) for line in runlist.read_text().splitlines()
               if line.strip() and not line.lstrip().startswith('#')})
# One directory listing instead of ~162,000 remote filesystem lookups.
existing = {p.name for p in base.iterdir() if p.is_file() and p.name.endswith('.root')}
complete, incomplete = [], []
with (out / 'tpcmon_file_completeness.csv').open('w', newline='') as f:
    writer = csv.writer(f)
    writer.writerow(['run', 'n_present', 'n_missing', 'missing_servers', 'status'])
    for run in runs:
        print(run)
        missing = [s for s in range(48) if f'Run_{run}-TPCMON_{s}.root' not in existing]
        ok = not missing
        (complete if ok else incomplete).append(run)
        writer.writerow([run, 48-len(missing), len(missing), ';'.join(map(str, missing)),
                         'COMPLETE' if ok else 'INCOMPLETE'])
(out / 'alltpc_runlist_FILES_COMPLETE.txt').write_text(''.join(f'{r}\n' for r in complete))
(out / 'alltpc_runlist_FILES_INCOMPLETE.txt').write_text(''.join(f'{r}\n' for r in incomplete))
print(f'Runs examined: {len(runs)}')
print(f'All 48 files present: {len(complete)}')
print(f'Missing at least one file: {len(incomplete)}')
print(f'Output directory: {out}')
