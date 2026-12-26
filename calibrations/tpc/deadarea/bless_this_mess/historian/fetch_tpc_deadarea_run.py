#! /cvmfs/sphenix.sdcc.bnl.gov/alma9.2-gcc-14.2.0/opt/sphenix/core/bin/python3

import argparse
import json
import os
import sys

from sqlalchemy import create_engine, text

from fetch_tpc_deadarea import METRICS, fetch_metric


DAQ_DATABASE = (
    "postgresql://phnxrc@sphnxdaqdbreplica.sdcc.bnl.gov/daq"
)

PROMETHEUS_STEP = "15s"


def get_run_times(runnumber):

    engine = create_engine(DAQ_DATABASE)

    query = text("""
        SELECT
            extract(epoch from brtimestamp AT TIME ZONE 'America/New_York')
                AS begin_run,
            extract(epoch from ertimestamp AT TIME ZONE 'America/New_York')
                AS end_run
        FROM run
        WHERE runnumber = :runnumber
    """)

    with engine.connect() as connection:
        result = connection.execute(
            query,
            {"runnumber": runnumber},
        ).fetchone()

    engine.dispose()

    if (
        result is None
        or result.begin_run is None
        or result.end_run is None
    ):
        raise RuntimeError(
            f"No valid DAQ begin/end time for run {runnumber}"
        )

    return int(result.begin_run), int(result.end_run)


def main():

    parser = argparse.ArgumentParser(
        description="Fetch TPC dead-area instrumentation for one run."
    )

    parser.add_argument(
        "runnumber",
        type=int,
        help="sPHENIX run number",
    )

    parser.add_argument(
        "--output-dir",
        default="raw",
        help="Top-level raw-data directory (default: raw)",
    )

    args = parser.parse_args()

    try:
        begin_run, end_run = get_run_times(args.runnumber)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"Run:       {args.runnumber}")
    print(f"Run Begin: {begin_run}")
    print(f"Run End:   {end_run}")
    print(f"Duration:  {end_run - begin_run} seconds")

    run_directory = os.path.join(
        args.output_dir,
        f"run_{args.runnumber}",
    )

    os.makedirs(run_directory, exist_ok=True)

    for short_name, metric in METRICS.items():

        try:
            data = fetch_metric(
                metric,
                begin_run,
                end_run,
                PROMETHEUS_STEP,
            )
        except Exception as exc:
            print(
                f"ERROR fetching {short_name}: {exc}",
                file=sys.stderr,
            )
            return 1

        output = os.path.join(
            run_directory,
            f"{short_name}.json",
        )

        with open(output, "w") as fout:
            json.dump(data, fout, indent=2)

        nseries = len(
            data.get("data", {}).get("result", [])
        )

        print(f"  {nseries} series")
        print(f"  wrote {output}")

    return 0


if __name__ == "__main__":
    sys.exit(main())

    
