# Development of the Epsilon-Based Calibration

## Motivation

The channel response information available from OnlMon provides a direct measurement of the performance of individual TPC channels, independent of whether the underlying hardware failure can be identified through electronics or HV monitoring.

The objective of this investigation was to develop a reliable method for converting these measurements into a quantitative estimate of relative channel response, designated epsilon.

## Challenges

Several complications were encountered during the development of this method:

- The expected channel response varies with radial position.
- Different populations of channels exhibited distinct bands in their measured response.
- Channels near sector boundaries have systematically different responses from channels in the sector interior.
- Hardware failures can affect entire HV stripes, FEEs or SAMPAs, rather than isolated channels.
- The normalization procedure must remain reliable in the presence of substantial dead areas.

## Development of the afterburner

The investigation led to several important features of the adopted calibration algorithm:

- Independent normalization for each side and radial layer.
- Identification and correction of distinct response populations.
- Definition of safe pads for evaluating detector response without contamination from sector-edge effects.
- Hierarchical identification of HV, FEE and SAMPA failures.
- Identification of remaining poorly responding individual channels, designated WTF channels.

The distinction between safe pads used to identify hardware failures and the complete population of pads affected by those failures is particularly important.

A hardware failure established using safe pads can justify masking additional affected pads outside the safe region.

## Outcome

Unlike several other investigations preserved in this archive, this development effort was successful and forms the scientific foundation of the adopted calibration procedure.

The operational implementation is contained in `determine/plot_tpc_epsilon_afterburner_sparse.C`.

The programs retained here represent intermediate stages of development, alternative algorithms and diagnostic studies. Their functionality has been superseded by the final afterburner, and they are not required for its execution.