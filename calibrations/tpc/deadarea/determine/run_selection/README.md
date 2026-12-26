# TPC Run Selection

## Purpose

This directory documents and reproduces the selection of sPHENIX physics runs used for TPC dead-channel calibration.

The procedure combines DAQ database information, operating-condition exclusions inherited from the TpcConditions investigation, and the availability of TPC online monitoring histograms.

The CAD utilities provide additional information for investigating failed dead-channel analyses but do not impose additional run-selection criteria.

## Run-selection history

| Selection stage | Runs retained | Runs removed |
|---|---:|---:|
| Original DAQ database selection | 3413 | — |
| TpcConditions exclusions | 3382 | 31 |
| TPCMON file completeness | 3202 | 180 |
| Successful dead-channel analysis | 3161 | 41 |
| Final physics run list | 3160 | 1 |

The first 31 exclusions were inherited from the earlier TpcConditions investigation:

- 8 runs for which Grafana records were unavailable.
- 23 runs for which the TPC was operated at standby voltage.

These exclusions are preserved in `../../BAD_RUNS.txt`. Their application has been independently validated here, but the original TpcConditions investigation is not repeated.

The final physics-list exclusion is run 69562, an AuAu Vernier scan. Its dead-channel calibration is retained.

## File inventory

| File | Purpose |
|---|---|
| `select_tpc_runs.sql` | Original DAQ database selection criteria. |
| `build_candidate_runlist.py` | Apply inherited TpcConditions exclusions. |
| `inventory_tpcmon_files.csh` | Generate an inventory of available TPCMON filenames. |
| `check_monitor_files.py` | Determine which candidate runs have all 48 required monitoring files. |
| `check_run_durations.py` | Retrieve run timestamps and durations from the DAQ database. |
| `check_completion.py` | Investigate missing dead-channel analysis results. |
| `cad/` | CAD luminosity-counting retrieval and run-to-store assignment. |

## Execution environment

Execute the commands from this directory using the standard sPHENIX software environment.

The deadarea external storage directory structure must already have been established using the setup procedure.

Access to the DAQ PostgreSQL replica and the central TPCMON histogram repository is required for complete reproduction.

## Step 1: Original DAQ database selection

The original selection query was recovered from PostgreSQL command history during validation on December 26, 2026.

The selection requires:

- Physics run type.
- Run number greater than or equal to 69235.
- Valid beginning and ending timestamps.
- Run duration strictly greater than five minutes.
- More than 500,000 events.
- Evidence of TPC participation through a recorded TPC physics output filename during the run.

The original run list was introduced into Git in commit `8fee912fdb2a0a34c2293720ed2fb1a765bc7dbd` on September 16, 2026.

Execute:

```tcsh
time psql -X -h sphnxdaqdbreplica.sdcc.bnl.gov -d daq -t -A -v ON_ERROR_STOP=1 -f select_tpc_runs.sql > ../../onlmon/monitor_stats/alltpc_runlist_RUNDATABASE.txt
```

Regression test:

```tcsh
cmp ../../onlmon/monitor_stats/alltpc_runlist_RUNDATABASE.txt ../../alltpc_runlist_RUNDATABASE.txt
echo $status
```

Expected result: 3413 runs and exit status zero.

## Step 2: Apply TpcConditions exclusions

```tcsh
python3 build_candidate_runlist.py
```

This script applies only the first two categories of `BAD_RUNS.txt`, corresponding to the 31 inherited operating-condition exclusions.

The resulting candidate list contains 3382 runs.

An independent historical reference can be constructed from the union of the complete and incomplete TPCMON run lists:

```tcsh
cat ../../alltpc_runlist_FILES_COMPLETE.txt ../../alltpc_runlist_FILES_INCOMPLETE.txt | sort -n > ../../onlmon/monitor_stats/candidates_reference.txt

cmp ../../alltpc_runlist_CANDIDATES.txt ../../onlmon/monitor_stats/candidates_reference.txt
echo $status
```

## Step 3: Inventory TPCMON files

The central online monitoring histogram repository is accessed through the `TPCMON` symbolic link in the deadarea directory.

If the link does not already exist, create it:

```tcsh
ln -s /sphenix/lustre01/sphnxpro/commissioning/online_monitoring/histograms/TPCMON ../../TPCMON
```

Generate the inventory:

```tcsh
time ./inventory_tpcmon_files.csh
```

The inventory is written to:

```text
../../onlmon/monitor_stats/MonitoredRuns.txt
```

The inventory covers run numbers 60000 through 89999, encompassing the relevant sPHENIX data-taking period.

The inventory is based on filenames rather than individual file metadata queries. This avoids the substantial filesystem overhead encountered in earlier implementations.

The inventory establishes filename availability, not ROOT file integrity.

## Step 4: Determine monitoring file completeness

```tcsh
time python3 check_monitor_files.py
```

A complete run requires monitoring files from all 48 TPCMON servers, numbered 0 through 47.

The expected results are:

- 3382 candidate runs.
- 3202 complete runs.
- 180 incomplete runs.

Regression tests:

```tcsh
cmp ../../onlmon/monitor_stats/tpcmon_file_completeness.csv ../../tpcmon_file_completeness.csv

cmp ../../onlmon/monitor_stats/alltpc_runlist_FILES_COMPLETE.txt ../../alltpc_runlist_FILES_COMPLETE.txt

cmp ../../onlmon/monitor_stats/alltpc_runlist_FILES_INCOMPLETE.txt ../../alltpc_runlist_FILES_INCOMPLETE.txt
```

All comparisons must return exit status zero.

## Step 5: Retrieve run durations

```tcsh
time python3 check_run_durations.py
```

Run beginning and ending timestamps are retrieved from the DAQ database for all 3382 candidate runs.

The resulting duration table is used for CAD store assignment and for evaluating the fraction of data-taking time retained by the calibration selection.

No additional duration cut is imposed at this stage.

Regression test:

```tcsh
cmp ../../onlmon/monitor_stats/run_durations.csv ../../run_durations.csv
echo $status
```

## Step 6: CAD store assignment

See `cad/README.md` for the independently validated CAD retrieval, event cleaning, and store-assignment procedures.

Of the 3382 candidate runs, 3379 were assigned to CAD luminosity-counting intervals. The three unassigned runs were retained in the final calibration list.

CAD store assignment is diagnostic and is not a calibration eligibility requirement.

## Step 7: Dead-channel analysis completion

The 3202 runs with complete monitoring input constitute the input population for dead-channel determination.

Historically, 3161 runs completed successfully and 41 failed.

Of the 41 failures:

- 36 belonged to five CAD stores in which every analyzed run failed.
- 5 were additional individual failures.

The final exclusion list is preserved in `../../BAD_RUNS.txt`.

Fresh validation of analysis completion is deferred until the dead-channel afterburner has been executed.

## Validation results

Validation was performed on phnxuser01 on December 26, 2026.

| Procedure | Execution time | Result |
|---|---:|---|
| Original DAQ database query | 9.09 s | Exact agreement |
| Candidate selection | — | Exact agreement |
| TPCMON filename inventory | 5.89 s | 544045 filenames |
| Monitoring file completeness | 1.42 s | Exact agreement |
| Run-duration retrieval | 0.88 s | Exact agreement |
| Live CAD retrieval | 4.06 s | Exact agreement |
| Offline CAD extraction | 0.40 s | Exact agreement |
| CAD event cleaning | 0.12 s | Exact agreement |
| CAD store assignment | 0.27 s | Exact agreement |

All tested historical run-selection tables were reproduced byte for byte.

The remaining validation task is to reproduce the historical dead-channel analysis completion results.