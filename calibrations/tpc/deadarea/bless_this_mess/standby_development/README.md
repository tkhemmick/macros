# Development of TPC Standby Identification

## Motivation

The determination of dead channels from run-integrated channel response measurements assumes that the TPC was operating under conditions suitable for physics data taking.

Periods during which the TPC was intentionally placed in standby must be distinguished from genuine detector failures.

The objective of this investigation was to identify reliable signatures of TPC standby operation using historical HV monitoring information.

## Preliminary investigations

Two exploratory programs are preserved here.

### test_hv_module.py

This program examines the voltage settings associated with an individual GEM module during a known standby interval.

Its purpose was to investigate the available monitoring quantities and their behavior during standby operation.

### test_hv_reference.py

This program retrieves the voltage setting history of the reference channel N.01.R1.G4 over an extended period.

The monitoring information is acquired in approximately 30-day intervals, combined into a single history and corrected for duplicate timestamps at interval boundaries.

The program identifies the distinct voltage settings and reports transitions between those settings.

## Outcome

These preliminary investigations contributed to the development of the more general standby identification machinery used in selecting runs for dead channel calibration.

Unlike the unsuccessful attempts to determine individual dead channels from electronics monitoring histories, the identification of standby periods remains relevant to the operational calibration procedure.

## Relationship to the final calibration

The operational standby identification machinery is maintained in `determine/run_selection/standby`.

The exploratory programs retained here contain hard-coded dates and hardware selections and have been superseded by the more general implementation.

They are preserved to document the development of the method rather than to provide an alternative operational procedure.