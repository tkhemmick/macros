#! /usr/bin/bash

RUNNUMBER=$1

if [ -z "${RUNNUMBER}" ]; then
    echo "Usage: $0 RUNNUMBER"
    exit 1
fi

RAWDIR="raw/run_${RUNNUMBER}"
PROCDIR="processed/run_${RUNNUMBER}"

RXFILE="${RAWDIR}/fee_rx_ready.json"
ELINKFILE="${RAWDIR}/fee_elink.json"
DCFILE="${RAWDIR}/digital_current.json"
HISTFILE="${PROCDIR}/tpc_historian.csv"

echo "========================================"
echo "Processing run ${RUNNUMBER}"
echo "========================================"

#
# Stage 1: raw Prometheus acquisition.
#
# The raw stage is complete only if ALL THREE files exist.
#
if [ -f "${RXFILE}" ] && \
   [ -f "${ELINKFILE}" ] && \
   [ -f "${DCFILE}" ]; then

    echo "Raw acquisition already complete -- skipping."

else

    echo "Raw acquisition incomplete -- fetching run ${RUNNUMBER}."

    ./fetch_tpc_deadarea_run.py ${RUNNUMBER}

    if [ $? -ne 0 ]; then
        echo "ERROR: raw acquisition failed for run ${RUNNUMBER}"
        exit 1
    fi

    #
    # Verify that the fetcher actually produced all expected products.
    #
    if [ ! -f "${RXFILE}" ] || \
       [ ! -f "${ELINKFILE}" ] || \
       [ ! -f "${DCFILE}" ]; then

        echo "ERROR: raw acquisition did not produce all expected files"
        exit 1
    fi
fi

#
# Stage 2: normalized historian.
#
if [ -f "${HISTFILE}" ]; then

    echo "Historian already complete -- skipping."

else

    echo "Building normalized historian."

    mkdir -p "${PROCDIR}"

    ./build_tpc_historian.py \
        "${RXFILE}" \
        "${ELINKFILE}" \
        "${DCFILE}" \
        --output "${HISTFILE}"

    if [ $? -ne 0 ]; then
        echo "ERROR: historian construction failed for run ${RUNNUMBER}"
        exit 1
    fi

    if [ ! -f "${HISTFILE}" ]; then
        echo "ERROR: historian file was not produced"
        exit 1
    fi
fi

echo
echo "Successfully completed run ${RUNNUMBER}"
exit 0
