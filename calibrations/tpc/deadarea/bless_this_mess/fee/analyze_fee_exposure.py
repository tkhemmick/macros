#!/usr/bin/env python3
"""Aggregate sPHENIX per-run FEE summaries into an Excel-friendly CSV.

Usage (bash, tcsh, etc.):
    python3 analyze_fee_exposure.py
    python3 analyze_fee_exposure.py --input-dir fee_intervals --output fee_exposure_by_run.csv

Definitions:
  live_time = sum(live_s) / sum(observed_s), with equal FEE weighting
              when all FEEs have identical monitoring coverage.
              For differing coverage, this is exposure weighted by observed time.
  live_run  = fraction of FEEs with ever_suspect == 0 AND positive observed
              time and no unknown/gap time (strict whole-run LIVE).
  gain      = live_time - live_run

Both fractions use the monitoring-observed window, not necessarily the DAQ
run's full start/end interval. Unknown/gaps are diagnosed separately.
"""
import argparse
import csv
import sys
from pathlib import Path

FIELDS = [
    'run', 'n_fee', 'live_time', 'live_run', 'gain', 'gain_pp',
    'n_ever_suspect', 'n_never_suspect', 'n_changed',
    'n_always_suspect', 'n_mixed', 'n_unknown', 'n_with_gaps',
    'n_run_live_strict', 'total_live_s', 'total_suspect_s',
    'total_unknown_s', 'total_observed_s', 'total_gap_s',
    'monitoring_coverage', 'min_fee_observed_s', 'max_fee_observed_s',
    'max_fee_gap_s', 'n_state_changes',
]

def number(row, key):
    try:
        return float(row[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f'Invalid {key}: {row.get(key)!r}') from exc

def aggregate(path, run):
    with path.open(newline='') as f:
        records = list(csv.DictReader(f))
    if len(records) != 624:
        raise ValueError(f'{path}: expected 624 FEEs, got {len(records)}')
    ids = set()
    for row in records:
        if int(row['run']) != run:
            raise ValueError(f'{path}: run mismatch: {row["run"]}')
        key = (row['hostname'], int(row['fee_id']))
        if key in ids:
            raise ValueError(f'{path}: duplicate FEE {key}')
        ids.add(key)
    sums = {key: sum(number(r, key) for r in records)
            for key in ('live_s', 'suspect_s', 'unknown_s', 'observed_s', 'gap_s')}
    n_ever = sum(int(number(r, 'ever_suspect')) != 0 for r in records)
    n_changed = sum(number(r, 'n_state_changes') > 0 for r in records)
    n_always_suspect = sum(number(r, 'suspect_s') > 0 and
                           number(r, 'live_s') == 0 and
                           number(r, 'unknown_s') == 0 for r in records)
    n_mixed = sum(number(r, 'live_s') > 0 and number(r, 'suspect_s') > 0
                  for r in records)
    n_unknown = sum(number(r, 'unknown_s') > 0 for r in records)
    n_with_gaps = sum(number(r, 'gap_s') > 0 for r in records)
    # Strict run-level LIVE: no suspect, unknown or monitoring gap exposure.
    n_strict = sum(number(r, 'ever_suspect') == 0 and
                   number(r, 'observed_s') > 0 and
                   number(r, 'unknown_s') == 0 and
                   number(r, 'gap_s') == 0 for r in records)
    observed = sums['observed_s']
    # A missing coverage warning is preferable to silently counting missing as LIVE.
    live_time = sums['live_s'] / observed if observed else 0.0
    live_run = n_strict / 624
    observed_by_fee = [number(r, 'observed_s') for r in records]
    gap_by_fee = [number(r, 'gap_s') for r in records]
    denom = observed + sums['gap_s']
    coverage = observed / denom if denom else 0.0
    return dict(run=run, n_fee=624, live_time=live_time,
                live_run=live_run, gain=live_time-live_run,
                gain_pp=100*(live_time-live_run),
                n_ever_suspect=n_ever, n_never_suspect=624-n_ever,
                n_changed=n_changed, n_always_suspect=n_always_suspect,
                n_mixed=n_mixed, n_unknown=n_unknown,
                n_with_gaps=n_with_gaps, n_run_live_strict=n_strict,
                total_live_s=sums['live_s'], total_suspect_s=sums['suspect_s'],
                total_unknown_s=sums['unknown_s'],
                total_observed_s=observed, total_gap_s=sums['gap_s'],
                monitoring_coverage=coverage,
                min_fee_observed_s=min(observed_by_fee),
                max_fee_observed_s=max(observed_by_fee),
                max_fee_gap_s=max(gap_by_fee),
                n_state_changes=sum(int(number(r, 'n_state_changes'))
                                    for r in records))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir', type=Path, default=Path('fee_intervals'))
    parser.add_argument('--output', type=Path, default=Path('fee_exposure_by_run.csv'))
    args = parser.parse_args()
    paths = sorted(args.input_dir.glob('run_*/fee_run_summary.csv'),
                   key=lambda p: int(p.parent.name.split('_')[-1]))
    if not paths:
        parser.error(f'No fee_run_summary.csv files in {args.input_dir}')
    results = []
    for path in paths:
        try:
            run = int(path.parent.name.split('_')[-1])
            results.append(aggregate(path, run))
        except Exception as exc:
            print(f'ERROR: {exc}', file=sys.stderr)
            return 1
    with args.output.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for result in results:
            writer.writerow({k: f'{v:.9f}' if isinstance(v, float) and k in
                             ('live_time', 'live_run', 'gain', 'gain_pp',
                              'monitoring_coverage') else v
                             for k, v in result.items()})
    print(f'Wrote {len(results)} runs to {args.output}')
    print(f'Runs with monitoring gaps: {sum(r["n_with_gaps"] > 0 for r in results)}')
    print(f'Runs with unknown states: {sum(r["n_unknown"] > 0 for r in results)}')
    print(f'Runs with gain > 1 percentage point: '
          f'{sum(r["gain_pp"] > 1 for r in results)}')
    print('Note: gain can be negative if monitoring coverage is incomplete; '
          'inspect diagnostics before interpreting such runs.')
    return 0

if __name__ == '__main__':
    sys.exit(main())
