# TPC Electronics Historian

## Motivation

The original approach to determining TPC dead areas relied upon the extensive historical monitoring information available through Prometheus.

The objective was to construct a unified description of the time-dependent status of the TPC electronics throughout physics data taking.

Such a description could potentially support detector acceptance calibrations with time resolution substantially finer than an individual DAQ run.

## Data acquisition

Three electronics monitoring quantities were selected for investigation:

- FEE receiver readiness.
- SAMPA e-link counts.
- Digital current status.

The acquisition machinery queried Prometheus for these quantities across the 24 production TPC EBDCs.

DAQ database information was used to establish the beginning and ending times of individual runs.

Raw monitoring information was acquired at a nominal sampling interval of 15 seconds and preserved in JSON format.

## Processing architecture

The processing machinery was designed for large-scale execution using Condor.

Each job was responsible for an individual run and performed two principal operations:

1. Acquisition of the raw monitoring histories.
2. Construction of a normalized electronics historian.

The processing scripts were designed to recognize previously completed stages, permitting interrupted production to resume without repeating all data acquisition.

Additional utilities were developed to inventory, compact and investigate the resulting electronics histories.

## Relationship to other investigations

The historian provided the underlying monitoring information for several subsequent investigations, particularly those involving e-link failures, FEE exposure and intermittent electronics behavior.

## Relationship to the final calibration

Although the historian provided substantial information about the behavior of the electronics, the final dead channel calibration was based instead upon direct channel response measurements from OnlMon.

The electronics historian is consequently not required for the operational calibration.

The acquisition and processing machinery is retained here as a record of the original approach and as a potential resource for future investigations of time-dependent electronics behavior.