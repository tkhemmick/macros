# Half-Sector Wiring Investigations

## Motivation

The interpretation of TPC channel response measurements requires a reliable correspondence between electronics channel identifiers and physical pad locations.

The TPC electronics organization also introduces subdivisions within sectors that are not necessarily apparent from the physical pad geometry alone.

Understanding these subdivisions was particularly important during the development of the epsilon normalization procedure.

## Approach

The electronics mapping was examined to establish the relationship between electronics channel ordering and the physical distribution of pads within each sector.

The investigation included the validation of half-sector wiring assignments and their relationship to the observed channel response populations.

## Outcome

The adopted afterburner incorporates the half-sector assignments into its normalization procedure.

This permits the identification and correction of distinct response populations before the final determination of poorly responding channels.

The operational calibration uses the established electronics mapping and the half-sector definitions incorporated into the final afterburner.

## Relationship to the final calibration

The historical validation macro `validate_tpc_halfsector_wiring.C` is retained here as a record of the investigation.

The operational calibration does not require this investigation to be repeated.

If the electronics mapping or detector wiring changes in the future, the methodology preserved here may be useful in establishing new assignments.