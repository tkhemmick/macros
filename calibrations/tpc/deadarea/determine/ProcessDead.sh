#!/bin/tcsh

#
# Establish the standard sPHENIX environment.
#
source /opt/sphenix/core/bin/sphenix_setup.csh -n new

#
# Optionally overlay a developer-specific environment.
# ../setup_local.csh is intentionally NOT kept in the repository.
#
if ( -e ../setup_local.csh ) then
    source ../setup_local.csh
endif

set PROCESS = $1
@ LINE = $PROCESS + 1

set RUNNUMBER = `sed -n "${LINE}p" ../alltpc_runlist_PRUNED.txt`

if ("$RUNNUMBER" == "") then
    echo "ERROR: no run number for process ${PROCESS}"
    exit 1
endif

echo "Condor process: ${PROCESS}"
echo "Run number:     ${RUNNUMBER}"

root -l -b -q "plot_tpc_epsilon_afterburner_sparse.C(${RUNNUMBER})"
# python3 build_fee_intervals.py ${RUNNUMBER}
#./ProcessOneRun.sh ${RUNNUMBER}

exit $status
