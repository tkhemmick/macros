# Preliminary Reconstruction-Based Investigations

## Motivation

A dead channel calibration derived from online monitoring information must ultimately be applicable to the channel identifiers and pad coordinates used in offline reconstruction.

An important stage of the development effort was therefore to establish an environment in which reconstructed TPC hits could be examined and compared with the independently determined dead channel maps.

## Approach

The macro `inspect_combined_reco.C` was developed using the existing sPHENIX combined reconstruction machinery as a starting point.

The investigation established the necessary input data, detector initialization, TPC unpacking and event selection procedures for examining TPC hits in the offline reconstruction environment.

This provided a developmental platform for investigating the correspondence between online monitoring information and offline reconstruction.

## Outcome

The reconstruction-based investigation subsequently evolved into the dedicated TpcHitPruner subsystem and its associated validation machinery.

The final validation approach measures TPC hit occupancies both before and after application of the dead channel calibration.

This provides a direct means of examining the effect of the calibration and identifying discrepancies between the predicted and observed detector response.

## Relationship to the final calibration

The operational reconstruction and validation macros are maintained in the `validate` directory.

The preliminary reconstruction macro retained here has been superseded by that machinery and is not required for its execution.