# E-link Dropout Investigations

## Motivation

This investigation explored whether the time history of TPC e-link dropouts could be used to determine dead channels independently of channel response measurements available from OnlMon.

The attraction of this approach was the possibility of identifying changes in detector acceptance on time scales shorter than an individual run.

## Approach

Electronics monitoring histories were examined to characterize e-link losses, intermediate states, transitions, correlations with receiver readiness, and the stability of electronics configurations within stores.

The investigations also considered whether individual FEEs exhibited characteristic patterns of failure.

## Principal limitation

Although e-link dropouts could be identified and their temporal behavior studied, we were unable to establish which individual TPC channels were affected by a particular e-link dropout.

Without this correspondence, the monitoring information could not be translated reliably into a channel-level dead map suitable for reconstruction.

## Conclusion

This approach was not incorporated into the final dead channel calibration procedure. Instead, the adopted procedure uses channel-level response information obtained from OnlMon.

## Future prospects

This investigation could become useful if a reliable mapping between individual e-link failures and affected TPC channels becomes available.

The source code is retained to preserve the investigative work and avoid unnecessary duplication of effort by future collaborators.
