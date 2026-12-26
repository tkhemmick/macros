#!/usr/bin/env python3

import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, text


DAQ_DATABASE = "postgresql://phnxrc@sphnxdaqdbreplica.sdcc.bnl.gov/daq"

INPUT_FILE = "tpc_beam_periods.json"
OUTPUT_FILE = "tpc_beam_period_times.json"

LOCAL_TIMEZONE = ZoneInfo("America/New_York")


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


def format_local_time(timestamp):
    return datetime.fromtimestamp(
        timestamp,
        tz=LOCAL_TIMEZONE,
    ).isoformat()


def main():

    with open(INPUT_FILE, "r") as infile:
        beam_periods = json.load(infile)

    output = {}

    for period, definition in beam_periods.items():

        first_run = int(definition["first_run"])
        last_run = int(definition["last_run"])

        print()
        print(f"{period}")
        print(f"  first run : {first_run}")
        print(f"  last run  : {last_run}")

        first_begin, first_end = get_run_times(first_run)
        last_begin, last_end = get_run_times(last_run)

        if first_begin >= first_end:
            raise RuntimeError(
                f"Invalid time ordering for first run {first_run}"
            )

        if last_begin >= last_end:
            raise RuntimeError(
                f"Invalid time ordering for last run {last_run}"
            )

        if first_begin >= last_end:
            raise RuntimeError(
                f"Invalid beam-period time ordering for {period}"
            )

        output[period] = {
            "first_run": first_run,
            "last_run": last_run,

            "begin_time": first_begin,
            "end_time": last_end,

            "begin_time_local": format_local_time(first_begin),
            "end_time_local": format_local_time(last_end),
        }

        print(
            f"  begin     : {first_begin}  "
            f"{format_local_time(first_begin)}"
        )
        print(
            f"  end       : {last_end}  "
            f"{format_local_time(last_end)}"
        )

    # Make sure the beam periods do not overlap in time.
    ordered = sorted(
        output.items(),
        key=lambda item: item[1]["begin_time"],
    )

    for i in range(1, len(ordered)):

        previous_name, previous = ordered[i - 1]
        current_name, current = ordered[i]

        if current["begin_time"] <= previous["end_time"]:
            raise RuntimeError(
                f"Beam periods overlap: "
                f"{previous_name} and {current_name}"
            )

    tmp_file = OUTPUT_FILE + ".tmp"

    with open(tmp_file, "w") as outfile:
        json.dump(output, outfile, indent=2)
        outfile.write("\n")

    os.replace(tmp_file, OUTPUT_FILE)

    print()
    print("TPC BEAM PERIOD TIME BUILD COMPLETE")
    print("-----------------------------------")
    print(f"beam periods : {len(output)}")
    print(f"Wrote: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
    
