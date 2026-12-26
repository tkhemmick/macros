# Historical Run-Selection Utilities

## Purpose

This directory preserves exploratory and superseded utilities developed during the investigation of TPC online monitoring information and run selection.

These files are retained for historical reference only. They are not required by the validated dead-channel calibration procedure.

## File inventory

| File | Original purpose |
|---|---|
| `prune_tpcmon_files.py` | Inventory available TPCMON files and determine run completeness. |
| `check_tpcmon_statistics.C` | Investigate the statistics of online monitoring histograms. |
| `plot_tpc_always.C` | Visualize the behavior of the Channels_Always histograms. |
| `tree_tpc_always.C` | Collect monitoring statistics into a ROOT tree for subsequent investigation. |
| `add_tpc_duration.C` | Associate run-duration information with monitoring statistics. |

## Reasons for archival

The original Python file-inventory procedure incurred substantial filesystem overhead when accessing the central monitoring histogram repository. A validation attempt ran for nearly four hours without completing.

The replacement procedure inventories filenames without requiring individual file metadata queries. It completed in approximately six seconds and reproduced the historical monitoring file completeness results exactly.

The ROOT monitoring-statistics utilities were useful during exploratory investigations but are not required by the final calibration algorithm.

Run-duration information is now retrieved directly from the DAQ database using the validated Python utility in `determine/run_selection/`.

## Operational status

No attempt has been made to restore the execution environment or repair relative paths for these archived utilities.

The validated operational software has no dependency on the contents of this directory.

These files are preserved on the personal development branch for historical completeness and are not intended for inclusion in the collaboration pull request.