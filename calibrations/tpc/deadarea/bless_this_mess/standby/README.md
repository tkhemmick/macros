# Standby Voltage and Reference-Time Determination

## Purpose

This directory preserves software developed to identify periods of TPC GEM standby voltage and establish stable reference times for investigations of GEM behavior.

An important application of the standby reference measurements was the determination of the number of inactive GEM stripes from GEM current draw. This approach was superseded by the final dead-channel determination algorithm, which identifies inactive GEM stripes directly from missing detector response in the TPCMON histograms. Consequently, neither GEM current measurements nor standby reference currents are required by the final calibration procedure.

This machinery is not required for the final dead-channel calibration procedure.

## Standby Run Exclusions

During inspection of historical voltage records, 23 runs were identified in which the TPC was included in the DAQ partition but its GEM voltages remained at standby.

These runs were excluded from both calibration determination and physics analysis because the TPC was not operational.

The authoritative list of these runs is retained in the top-level `BAD_RUNS.txt`. The software in this directory has not been demonstrated to reproduce that run selection automatically.

## Preserved Software

- `fetch_tpc_standby_reference.py`: Retrieve reference module voltage history.
- `build_tpc_standby_intervals.py`: Identify candidate standby intervals.
- `fetch_tpc_standby_measurements.py`: Retrieve GEM measurements during candidate intervals.
- `build_tpc_standby_reference_times.py`: Determine settled standby intervals and reference times.
- `build_tpc_beam_period_times.py`: Determine beam-period time boundaries.
- `build_tpc_standby_beam_periods.py`: Associate standby reference times with beam periods.
- `fetch_cad_lumi_counting.py`: Retrieve CAD luminosity-counting records.
- `clean_cad_lumi_counting.py`: Process CAD luminosity-counting records.
- `peek_standby.py`: Exploratory standby voltage inspection.

## Preserved Results

- `tpc_standby_intervals.json`: 721 candidate standby intervals.
- `tpc_standby_reference_times.json`: 721 certified standby intervals and their reference times.

## Historical Regression Test

On December 26, 2026, the settled standby reference-time calculation was independently reproduced in a fresh repository clone.

The original 721 GEM measurement JSON files, occupying approximately 805 MB, were copied into temporary validation storage and verified byte for byte against the original files.

Execution of `build_tpc_standby_reference_times.py` reproduced the preserved output JSON byte for byte.

The initial reference module voltage history was not located. The initial retrieval and candidate interval determination stages were therefore not independently reproduced.

## Archive Status

This directory is retained for historical reference. Its software is not an operational dependency of dead-channel calibration or validation.

No further path maintenance, external database retrieval, or execution testing is required. This directory is not intended for inclusion in the collaboration repository.

## Relocated CAD utilities

The scripts `fetch_cad_lumi_counting.py` and `clean_cad_lumi_counting.py` were originally developed during the standby investigation. Although the standby-based dead-channel determination method was abandoned, these scripts provided useful CAD store information for subsequent run-selection diagnostics.

They have therefore been relocated to `determine/run_selection/cad/`, where they form part of a fully validated, independent CAD information package. No operational dependency on this historical archive remains.