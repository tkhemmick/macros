# Early Dead Channel Map Investigations

## Motivation

The initial determination of dead channels from TPC online monitoring data raised two important questions:

- How reproducible are the identified dead areas from run to run?
- Can the persistence of poorly responding channels be used to distinguish genuine hardware failures from statistical fluctuations and intermittent detector behavior?

## Approach

Dead channel maps were compared between runs, including investigations of possible offsets in channel correspondence.

Particular attention was given to channels classified as WTF, meaning poorly responding channels not already attributed to an identifiable HV, FEE or SAMPA failure.

Persistence studies considered both the frequency with which a channel was classified as poorly responding and the continuity of that classification across successive runs.

Spatial visualization was used to examine the geometric distribution of dead areas within the TPC.

## Source inventory

- `compare_dead_maps.C` — comparison of dead channel maps.
- `compare_dead_maps_offsets.C` — investigation of channel correspondence and offsets.
- `count_tpc_wtf_persistence.C` — persistence of WTF channel classifications.
- `count_tpc_wtf_persistence_by_category.C` — persistence studies incorporating channel categories.
- `count_tpc_wtf_severity_persistence.C` — investigation of the relationship between response severity and persistence.
- `plot_tpc_dead_xy.C` — spatial visualization of dead areas.

## Relationship to the final calibration

The adopted calibration procedure determines dead channels independently for each accepted run using normalized channel response measurements from OnlMon.

Persistence across multiple runs is not a prerequisite for masking a poorly responding channel.

These earlier investigations are retained as scientific background and may be useful in future studies of intermittent detector behavior. They are not required for the determination or validation of the current calibration.